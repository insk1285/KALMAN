"""Fixed-ladder grids, live paper: G2 (G2_PREREG.md) and G3 (G3_PREREG.md). Paper only: no keys, no orders.

Limit buys rest at fixed steps below an anchor; a filled step gets a limit sell one step up;
when that sells the buy is placed again. Fills come from completed 10-minute candles in time
order (strictly through the price), and every fill is written to a brokerage-style history.

State (under --state; G3 uses grid3/):
  grid2/state.json     ladder, account, per-coin candle cursor, rules digest
  grid2/orders.csv     append-only fill history
  grid2/summary.json   what the KALMAN app shows
  grid2/equity.csv     one row per run: account value and filled steps (app: peak and drawdown)

Usage: python grid_paper.py --state <dir> [--grid g2|g3]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from live_paper import COINS, book_sides, ceil10, ceil_tick, get, iso, kst, parse, tick_of

RULES = {
    "name": "G2 fixed-ladder grid",
    "coins": ["BTC", "ETH", "XRP", "SOL"],
    "step": 0.03,
    "levels": 10,
    "unit_krw": 20_000,
    "fee": 0.0005,
    "account": "G2-GRID",
    "cash": 1_000_000,
}
RULES_G3 = {
    "name": "G3 wide fixed-ladder grid",
    "coins": list(COINS),
    "step": 0.03,
    "levels": 10,
    "unit_krw": 6_000,
    "fee": 0.0005,
    "account": "G3-WIDE",
    "cash": 1_200_000,
}


def digest(rules: dict) -> str:
    return hashlib.sha256(json.dumps(rules, sort_keys=True).encode()).hexdigest()


DIGEST = digest(RULES)
GRIDS = {"g2": RULES, "g3": RULES_G3}
FIELDS = ["order_id", "account", "time_utc", "time_kst", "coin", "side", "type", "reason", "level",
          "price", "qty", "krw", "fee_krw", "cash_after", "pnl_krw", "note"]
M10 = timedelta(minutes=10)


def floor_tick(x: float, tick: float) -> float:
    return round(math.floor(x / tick + 1e-9) * tick, 10) if tick > 0 else x


def new_state(now: datetime, books: dict, rules: dict = RULES) -> dict:
    coins = {}
    for c in rules["coins"]:
        bids, asks = book_sides(books[c])
        anchor = (bids[0][0] + asks[0][0]) / 2
        tick = tick_of(bids + asks)
        levels = []
        for k in range(1, rules["levels"] + 1):
            upper = anchor * (1 - rules["step"] * (k - 1))
            levels.append({"k": k, "buy": floor_tick(anchor * (1 - rules["step"] * k), tick),
                           "sell": ceil_tick(upper, tick), "state": "buy", "since_utc": iso(now),
                           "qty": 0.0, "cost_krw": 0.0, "round_trips": 0})
        coins[c] = {"anchor": anchor, "tick": tick, "cursor_utc": iso(ceil10(now)), "levels": levels}
    return {"schema": "kalman-grid-paper-state/1", "rules_digest": digest(rules), "started_utc": iso(now),
            "last_run_utc": None, "next_id": 1, "cash": float(rules["cash"]), "realized": 0.0, "fees": 0.0,
            "buys": 0, "sells": 0, "rejected": 0, "coins": coins}


def candles10(coin: str, since: datetime, now: datetime) -> list[dict]:
    """Completed 10-minute candles with start >= since, oldest first (paginates back)."""
    out: dict[str, dict] = {}
    to = now
    for _ in range(20):
        rows = get(f"https://api.upbit.com/v1/candles/minutes/10?market=KRW-{coin}&count=200&to={iso(to)}")
        time.sleep(0.13)
        if not rows:
            break
        for r in rows:
            out[r["candle_date_time_utc"]] = r
        oldest = parse(rows[-1]["candle_date_time_utc"] + "Z")
        if oldest <= since or len(rows) < 200:
            break
        to = oldest
    res = []
    for k in sorted(out):
        t = parse(k + "Z")
        if t >= since and t + M10 <= now:
            res.append({"t": t, "low": float(out[k]["low_price"]), "high": float(out[k]["high_price"])})
    return res


def run(state: dict, candles: dict[str, list[dict]], now: datetime, rules: dict = RULES) -> list[dict]:
    gid = rules["account"].split("-")[0]
    if state["rules_digest"] != digest(rules):
        raise SystemExit(f"{gid} rules changed since this paper state began; start a new account instead")
    fee, unit = rules["fee"], rules["unit_krw"]
    orders = []

    def record(coin, when, **kw):
        o = {"order_id": f"{gid}-{state['next_id']:06d}", "account": rules["account"], "time_utc": iso(when),
             "time_kst": kst(when), "coin": coin, "cash_after": round(state["cash"], 2), **kw}
        state["next_id"] += 1
        orders.append(o)

    for coin, cs in state["coins"].items():
        cursor = parse(cs["cursor_utc"])
        for c in candles.get(coin, []):
            if c["t"] < cursor:
                continue
            end = c["t"] + M10
            for lv in cs["levels"]:
                if parse(lv["since_utc"]) > c["t"]:
                    continue  # placed during/after this candle
                if lv["state"] == "sell" and c["high"] > lv["sell"]:
                    gross = lv["qty"] * lv["sell"]
                    f = gross * fee
                    pnl = gross - f - lv["cost_krw"]
                    state["cash"] += gross - f
                    state["realized"] += pnl
                    state["fees"] += f
                    state["sells"] += 1
                    lv.update(state="buy", since_utc=iso(end), round_trips=lv["round_trips"] + 1)
                    record(coin, end, side="SELL", type="LIMIT", reason="grid_sell", level=lv["k"], price=lv["sell"],
                           qty=lv["qty"], krw=round(gross, 2), fee_krw=round(f, 2), pnl_krw=round(pnl, 2),
                           note=f"{lv['k']}단 매수분을 위 계단에서 매도, {lv['k']}단 매수 재등록")
                    lv.update(qty=0.0, cost_krw=0.0)
                elif lv["state"] == "buy" and c["low"] < lv["buy"]:
                    f = unit * fee
                    if state["cash"] < unit + f:
                        state["rejected"] += 1
                        record(coin, end, side="BUY", type="LIMIT", reason="rejected_cash", level=lv["k"], price=lv["buy"],
                               note="현금 부족, 주문 유지")
                        continue
                    qty = unit / lv["buy"]
                    state["cash"] -= unit + f
                    state["fees"] += f
                    state["buys"] += 1
                    lv.update(state="sell", since_utc=iso(end), qty=qty, cost_krw=unit + f)
                    record(coin, end, side="BUY", type="LIMIT", reason="grid_buy", level=lv["k"], price=lv["buy"], qty=qty,
                           krw=unit, fee_krw=round(f, 2), note=f"{lv['k']}단 체결, 매도 {lv['sell']:g} 등록")
            cursor = end
        cs["cursor_utc"] = iso(max(cursor, parse(cs["cursor_utc"])))
    state["last_run_utc"] = iso(now)
    return orders


def summarize(state: dict, books: dict, orders_all: list[dict], runs: int, rules: dict = RULES) -> dict:
    value = 0.0
    coins = []
    for coin, cs in state["coins"].items():
        bids, asks = book_sides(books[coin])
        held = sum(lv["qty"] for lv in cs["levels"] if lv["state"] == "sell")
        v = held * bids[0][0] * (1 - rules["fee"])
        cost = sum(lv["cost_krw"] for lv in cs["levels"] if lv["state"] == "sell")
        value += v
        coins.append({"coin": coin, "anchor": cs["anchor"], "bid": bids[0][0], "ask": asks[0][0],
                      "from_anchor_pct": round((bids[0][0] / cs["anchor"] - 1) * 100, 2),
                      "held_qty": held, "held_cost_krw": round(cost, 2), "held_value_krw": round(v, 2),
                      "levels": cs["levels"]})
    equity = state["cash"] + value
    return {"schema": "kalman-grid-paper/1", "paper_only": True, "actual_orders": 0, "rules": rules, "rules_digest": digest(rules),
            "started_utc": state["started_utc"], "last_run_utc": state["last_run_utc"], "runs": runs,
            "account": {"id": rules["account"], "initial_krw": rules["cash"], "cash_krw": round(state["cash"], 2),
                        "positions_krw": round(value, 2), "equity_krw": round(equity, 2),
                        "return_pct": round((equity / rules["cash"] - 1) * 100, 4), "realized_krw": round(state["realized"], 2),
                        "fees_krw": round(state["fees"], 2), "buys": state["buys"], "sells": state["sells"], "rejected": state["rejected"]},
            "coins": coins, "orders": orders_all[-200:][::-1]}


def append_equity(path: Path, summary: dict) -> None:
    """Record this run's account value. Reporting only; the engine never reads it back."""
    new = not path.exists()
    held = sum(lv["state"] == "sell" for c in summary["coins"] for lv in c["levels"])
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        if new:
            w.writerow(["time_utc", "equity_krw", "held_steps"])
        w.writerow([summary["last_run_utc"], summary["account"]["equity_krw"], held])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    ap.add_argument("--grid", choices=sorted(GRIDS), default="g2")
    args = ap.parse_args()
    rules, name = GRIDS[args.grid], "grid" + args.grid[1:]
    root = Path(args.state) / name
    root.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    books = {b["market"][4:]: b for b in get("https://api.upbit.com/v1/orderbook?markets=" + ",".join(f"KRW-{c}" for c in rules["coins"]))}
    sp = root / "state.json"
    state = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else new_state(now, books, rules)
    candles = {c: candles10(c, parse(cs["cursor_utc"]), now) for c, cs in state["coins"].items()}
    orders = run(state, candles, now, rules)
    op = root / "orders.csv"
    new = not op.exists()
    with op.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        if new:
            w.writeheader()
        for o in orders:
            w.writerow({k: o.get(k) for k in FIELDS})
    sp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    with (root / "runs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"time_utc": iso(now), "orders": len(orders),
                            "candles": {c: len(v) for c, v in candles.items()}}) + "\n")
    with op.open(encoding="utf-8") as f:
        all_orders = list(csv.DictReader(f))
    runs = sum(1 for _ in (root / "runs.jsonl").open(encoding="utf-8"))
    summary = summarize(state, books, all_orders, runs, rules)
    (root / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    append_equity(root / "equity.csv", summary)
    print(f"[{name}] {iso(now)} orders={len(orders)} cash={state['cash']:.0f} "
          + " ".join(f"{c}:{sum(l['state'] == 'sell' for l in cs['levels'])}/{rules['levels']}" for c, cs in state["coins"].items()))


if __name__ == "__main__":
    main()
