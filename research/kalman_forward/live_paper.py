"""G1 live-book paper trading (see G1_PREREG.md). Paper only: no keys, no orders.

Each run reads the public Upbit order books and candles, decides with the frozen RULES,
simulates fills against the live book and appends them to an order history, like a
brokerage statement.

State (under --state):
  live/state.json     accounts, open lots, episodes, rules digest
  live/orders.csv     append-only order/fill history
  live/runs.jsonl     one line per run: signals, skips
  live/summary.json   what the KALMAN app shows

Usage: python live_paper.py --state <dir>
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics as st
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

COINS = ["BTC", "ETH", "XRP", "SOL", "DOGE", "ADA", "AVAX", "LINK", "XLM", "TRX",
         "BCH", "ETC", "HBAR", "SUI", "DOT", "ATOM", "NEAR"]
RULES = {
    "name": "G1 single-coin drop grid",
    "coins": COINS,
    "trigger_r24_max": math.log(0.92),
    "trigger_r24_min_exclusive": math.log(0.75),
    "market_median_r24_min_exclusive": math.log(0.97),
    "max_spread_bp": 40.0,
    "episode_hours": 24,
    "grid_step": 0.02,
    "max_units_per_episode": 5,
    "unit_krw": 20_000,
    "fee": 0.0005,
    "accounts": {
        "G1-T8": {"cash": 1_000_000, "target": 0.08, "time_exit_hours": 72},
        "G1-H72": {"cash": 1_000_000, "target": None, "time_exit_hours": 72},
    },
}
DIGEST = hashlib.sha256(json.dumps(RULES, sort_keys=True).encode()).hexdigest()
FIELDS = ["order_id", "account", "time_utc", "time_kst", "coin", "side", "type", "reason", "lot_id",
          "price", "qty", "krw", "fee_krw", "mid", "slip_bp", "cash_after", "pnl_krw", "note"]
H = timedelta(hours=1)
KST = timezone(timedelta(hours=9))


# ---------------------------------------------------------------- helpers
def iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s: str) -> datetime:
    return datetime.strptime(s.rstrip("Z"), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def kst(t: datetime) -> str:
    return t.astimezone(KST).strftime("%Y-%m-%d %H:%M:%S")


def book_sides(book: dict) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    u = book["orderbook_units"]
    return ([(float(x["bid_price"]), float(x["bid_size"])) for x in u],
            [(float(x["ask_price"]), float(x["ask_size"])) for x in u])


def tick_of(levels: list[tuple[float, float]]) -> float:
    ps = sorted({p for p, _ in levels})
    d = [round(b - a, 10) for a, b in zip(ps, ps[1:]) if b > a]
    return min(d) if d else 0.0


def buy_walk(asks: list[tuple[float, float]], krw: float) -> tuple[float, float] | None:
    """Spend `krw` (before fee) into the ask book -> (avg price, qty); None if too thin."""
    left, qty = krw, 0.0
    for p, q in asks:
        take = min(left, p * q)
        qty += take / p
        left -= take
        if left <= 1e-9:
            return krw / qty, qty
    return None


def sell_walk(bids: list[tuple[float, float]], qty: float) -> float | None:
    """Sell `qty` into the bid book -> avg price; None if too thin."""
    left, krw = qty, 0.0
    for p, q in bids:
        take = min(left, q)
        krw += take * p
        left -= take
        if left <= 1e-12:
            return krw / qty
    return None


def ceil10(t: datetime) -> datetime:
    return datetime.fromtimestamp(math.ceil(t.timestamp() / 600) * 600, timezone.utc)


def floor10(t: datetime) -> datetime:
    return datetime.fromtimestamp(math.floor(t.timestamp() / 600) * 600, timezone.utc)


def ceil_tick(x: float, tick: float) -> float:
    return round(math.ceil(x / tick - 1e-9) * tick, 10) if tick > 0 else x


# ---------------------------------------------------------------- market access
def get(url: str):
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"accept": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.load(r)
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1 + attempt)


class Market:
    """Live Upbit public data for one run."""

    def __init__(self, now: datetime):
        self.now = now
        self.books = {b["market"][4:]: b for b in get("https://api.upbit.com/v1/orderbook?markets=" + ",".join(f"KRW-{c}" for c in COINS))}
        self.flags = {}
        for m in get("https://api.upbit.com/v1/market/all?is_details=true"):
            if m["market"].startswith("KRW-"):
                ev = m.get("market_event") or {}
                self.flags[m["market"][4:]] = bool(ev.get("warning")) or any((ev.get("caution") or {}).values())
        hour = now.replace(minute=0, second=0, microsecond=0)
        self.hourly = {}
        for c in COINS:
            rows = get(f"https://api.upbit.com/v1/candles/minutes/60?market=KRW-{c}&count=25&to={iso(hour)}")
            self.hourly[c] = [(parse(r["candle_date_time_utc"] + "Z"), float(r["trade_price"])) for r in reversed(rows)]
            time.sleep(0.13)
        self._minutes: dict[str, list] = {}

    def minutes10(self, coin: str, since: datetime) -> list[tuple[datetime, float]]:
        """Completed 10-minute candles (start, high) starting at or after `since`."""
        if coin not in self._minutes:
            rows = get(f"https://api.upbit.com/v1/candles/minutes/10?market=KRW-{coin}&count=200")
            self._minutes[coin] = [(parse(r["candle_date_time_utc"] + "Z"), float(r["high_price"])) for r in reversed(rows)]
            time.sleep(0.13)
        return [(t, h) for t, h in self._minutes[coin] if t >= since and t + timedelta(minutes=10) <= self.now]


# ---------------------------------------------------------------- engine
def new_state(now: datetime) -> dict:
    return {
        "schema": "kalman-live-paper-state/1",
        "rules_digest": DIGEST,
        "started_utc": iso(now),
        "last_run_utc": None,
        "next_id": 1,
        "accounts": {k: {"cash": v["cash"], "lots": [], "realized": 0.0, "fees": 0.0, "buys": 0, "sells": 0}
                     for k, v in RULES["accounts"].items()},
        "episodes": {},
        "episode_count": 0,
    }


def signals(m) -> list[dict]:
    r24 = {}
    for c in COINS:
        rows = m.hourly.get(c, [])
        if len(rows) >= 25 and rows[-1][0] - rows[-25][0] == 24 * H:
            r24[c] = math.log(rows[-1][1] / rows[-25][1])
    out = []
    for c in COINS:
        if c not in r24:
            out.append({"coin": c, "status": "no_data"})
            continue
        others = [v for k, v in r24.items() if k != c]
        med = st.median(others) if len(others) >= 8 else None
        bids, asks = book_sides(m.books[c])
        mid = (bids[0][0] + asks[0][0]) / 2
        spread = (asks[0][0] - bids[0][0]) / mid * 1e4
        hit = (r24[c] <= RULES["trigger_r24_max"] and r24[c] > RULES["trigger_r24_min_exclusive"]
               and med is not None and med > RULES["market_median_r24_min_exclusive"])
        status = "trigger" if hit else "quiet"
        if r24[c] <= RULES["trigger_r24_min_exclusive"]:
            status = "collapse_excluded"
        elif r24[c] <= RULES["trigger_r24_max"] and not hit:
            status = "market_not_calm"
        out.append({"coin": c, "r24_pct": round((math.exp(r24[c]) - 1) * 100, 2),
                    "market_median_pct": None if med is None else round((math.exp(med) - 1) * 100, 2),
                    "spread_bp": round(spread, 1), "flagged": m.flags.get(c, False), "status": status,
                    "hour_utc": iso(m.hourly[c][-1][0])})
    return out


def run(state: dict, m, now: datetime) -> tuple[list[dict], dict]:
    if state["rules_digest"] != DIGEST:
        raise SystemExit("G1 rules changed since this paper state began; start a new account instead")
    orders: list[dict] = []
    fee = RULES["fee"]

    def record(acct: str, a: dict, **kw) -> dict:
        o = {"order_id": f"G1-{state['next_id']:06d}", "account": acct, "time_utc": iso(kw.pop("when", now)),
             "cash_after": round(a["cash"], 2), **kw}
        o["time_kst"] = kst(parse(o["time_utc"]))
        state["next_id"] += 1
        orders.append(o)
        return o

    prev = parse(state["last_run_utc"]) if state["last_run_utc"] else None

    # 1) exits
    for acct, a in state["accounts"].items():
        cfg = RULES["accounts"][acct]
        keep = []
        for lot in a["lots"]:
            bids, asks = book_sides(m.books[lot["coin"]])
            mid = (bids[0][0] + asks[0][0]) / 2
            sold = None
            if lot.get("target"):
                # Candles completed before the previous run were already checked then.
                start = ceil10(parse(lot["placed_utc"]))
                if prev:
                    start = max(start, floor10(prev))
                for t, high in m.minutes10(lot["coin"], start):
                    if high > lot["target"]:
                        sold = ("LIMIT", "take_profit", lot["target"], t + timedelta(minutes=10), "10분봉 고가가 목표가 초과")
                        break
                if not sold and bids[0][0] >= lot["target"]:
                    sold = ("LIMIT", "take_profit", lot["target"], now, "최우선 매수호가가 목표가 이상")
            if not sold and now - parse(lot["entry_utc"]) >= timedelta(hours=cfg["time_exit_hours"]):
                px = sell_walk(bids, lot["qty"])
                if px is None:
                    keep.append(lot)
                    record(acct, a, coin=lot["coin"], side="SELL", type="MARKET", reason="time_exit_skipped",
                           lot_id=lot["lot_id"], note="호가 부족으로 이번 실행에서 매도 못함")
                    continue
                sold = ("MARKET", "time_exit", px, now, "72시간 경과 시장가 매도")
            if not sold:
                keep.append(lot)
                continue
            typ, reason, px, when, note = sold
            gross = lot["qty"] * px
            f = gross * fee
            a["cash"] += gross - f
            pnl = gross - f - lot["cost_krw"]
            a["realized"] += pnl
            a["fees"] += f
            a["sells"] += 1
            record(acct, a, when=when, coin=lot["coin"], side="SELL", type=typ, reason=reason, lot_id=lot["lot_id"],
                   price=px, qty=lot["qty"], krw=round(gross, 2), fee_krw=round(f, 2), mid=mid,
                   slip_bp=round((mid - px) / mid * 1e4, 2) if typ == "MARKET" else None, pnl_krw=round(pnl, 2), note=note)
        a["lots"] = keep

    # 2) signals and episodes
    sig = signals(m)
    for s in sig:
        if s["status"] != "trigger":
            continue
        end = parse(s["hour_utc"]) + H + timedelta(hours=RULES["episode_hours"])
        ep = state["episodes"].get(s["coin"])
        if ep and parse(ep["expires_utc"]) > now:
            ep["expires_utc"] = iso(max(parse(ep["expires_utc"]), end))
        else:
            state["episode_count"] += 1
            state["episodes"][s["coin"]] = {"id": state["episode_count"], "start_utc": iso(now), "expires_utc": iso(end),
                                            "units": 0, "last_fill": None, "r24_pct": s["r24_pct"]}

    # 3) buys
    by = {s["coin"]: s for s in sig}
    skips = []
    for coin, ep in list(state["episodes"].items()):
        if parse(ep["expires_utc"]) <= now:
            del state["episodes"][coin]
            continue
        if ep["units"] >= RULES["max_units_per_episode"]:
            continue
        bids, asks = book_sides(m.books[coin])
        if ep["units"] and asks[0][0] > ep["last_fill"] * (1 - RULES["grid_step"]):
            continue
        s = by.get(coin, {})
        if m.flags.get(coin) or (s.get("spread_bp") or 0) > RULES["max_spread_bp"]:
            skips.append({"coin": coin, "reason": "flagged" if m.flags.get(coin) else "wide_spread", "spread_bp": s.get("spread_bp")})
            continue
        fill = buy_walk(asks, RULES["unit_krw"])
        if fill is None:
            skips.append({"coin": coin, "reason": "thin_book"})
            continue
        px, qty = fill
        mid = (bids[0][0] + asks[0][0]) / 2
        tick = tick_of(asks + bids)
        reason = "entry" if ep["units"] == 0 else "grid_add"
        for acct, a in state["accounts"].items():
            cfg = RULES["accounts"][acct]
            f = RULES["unit_krw"] * fee
            if a["cash"] < RULES["unit_krw"] + f:
                record(acct, a, coin=coin, side="BUY", type="MARKET", reason="rejected_cash", note="현금 부족")
                continue
            a["cash"] -= RULES["unit_krw"] + f
            a["fees"] += f
            a["buys"] += 1
            lot = {"lot_id": f"{acct}-{state['next_id']:06d}", "coin": coin, "episode": ep["id"], "entry_utc": iso(now),
                   "placed_utc": iso(now), "price": px, "qty": qty, "cost_krw": RULES["unit_krw"] + f,
                   "target": ceil_tick(px * (1 + cfg["target"]), tick) if cfg["target"] else None}
            a["lots"].append(lot)
            record(acct, a, coin=coin, side="BUY", type="MARKET", reason=reason, lot_id=lot["lot_id"], price=px, qty=qty,
                   krw=RULES["unit_krw"], fee_krw=round(f, 2), mid=mid, slip_bp=round((px - mid) / mid * 1e4, 2),
                   note=(f"지정가 매도 {lot['target']:g} 등록" if lot["target"] else "72시간 보유 후 매도"))
        ep["units"] += 1
        ep["last_fill"] = px
    state["last_run_utc"] = iso(now)
    return orders, {"time_utc": iso(now), "signals": sig, "skips": skips, "orders": len(orders)}


def summarize(state: dict, m, orders_all: list[dict], runs: int, log: dict | None = None) -> dict:
    accts = []
    lots_out = []
    for acct, a in state["accounts"].items():
        cfg = RULES["accounts"][acct]
        value = 0.0
        for lot in a["lots"]:
            bids, _ = book_sides(m.books[lot["coin"]])
            v = lot["qty"] * bids[0][0] * (1 - RULES["fee"])
            value += v
            lots_out.append({**lot, "account": acct, "bid": bids[0][0], "value_krw": round(v, 2),
                             "unrealized_krw": round(v - lot["cost_krw"], 2)})
        equity = a["cash"] + value
        accts.append({"id": acct, "target_pct": cfg["target"] and cfg["target"] * 100, "time_exit_hours": cfg["time_exit_hours"],
                      "initial_krw": cfg["cash"], "cash_krw": round(a["cash"], 2), "positions_krw": round(value, 2),
                      "equity_krw": round(equity, 2), "return_pct": round((equity / cfg["cash"] - 1) * 100, 4),
                      "realized_krw": round(a["realized"], 2), "fees_krw": round(a["fees"], 2),
                      "buys": a["buys"], "sells": a["sells"], "open_lots": len(a["lots"])})
    return {"schema": "kalman-live-paper/1", "paper_only": True, "actual_orders": 0, "rules": RULES, "rules_digest": DIGEST,
            "started_utc": state["started_utc"], "last_run_utc": state["last_run_utc"], "runs": runs,
            "episodes_total": state["episode_count"], "active_episodes": state["episodes"],
            "accounts": accts, "open_lots": lots_out, "orders": orders_all[-200:][::-1],
            "last_signals": (log or {}).get("signals", []), "last_skips": (log or {}).get("skips", [])}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    root = Path(ap.parse_args().state) / "live"
    root.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    sp = root / "state.json"
    state = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else new_state(now)
    m = Market(now)
    orders, log = run(state, m, now)
    op = root / "orders.csv"
    new = not op.exists()
    with op.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        if new:
            w.writeheader()
        for o in orders:
            w.writerow({k: o.get(k) for k in FIELDS})
    with (root / "runs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(log, ensure_ascii=False) + "\n")
    sp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    with op.open(encoding="utf-8") as f:
        all_orders = list(csv.DictReader(f))
    runs = sum(1 for _ in (root / "runs.jsonl").open(encoding="utf-8"))
    (root / "summary.json").write_text(json.dumps(summarize(state, m, all_orders, runs, log), ensure_ascii=False, indent=1), encoding="utf-8")
    trig = [s["coin"] for s in log["signals"] if s["status"] == "trigger"]
    print(f"[live] {iso(now)} orders={len(orders)} triggers={trig} episodes={list(state['episodes'])}")


if __name__ == "__main__":
    main()
