"""Hourly Upbit order-book snapshots for execution validation (diagnostics only).

Never reads or writes the paper ledger (G138: quote diagnostics never write the ledger).
For each coin it records spread, depth within ±0.5/1/2% of mid and the slippage of
walking the book for the engine's real lot sizes, so the paper engine's execution
assumptions can be checked against observed books:

  * time exit sells at open x (1 - 0.05%)       -> sell slippage vs mid against 5 bp
    (sell_vs_bid isolates book depth from a tick-limited spread)
  * a limit buy fills only if price trades 0.15% through it (strict cross) -> spread vs 15 bp

Output (under --state):
  books/YYYY-MM-DD.csv   one row per coin per run (UTC date of the snapshot)
  books/summary.json     per-coin rolling statistics read by the KALMAN app

Usage: python books.py --state <dir>
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics as st
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

PROTOCOL = Path(__file__).resolve().parent.parent / "kalman_crypto" / "models" / "grid_g137_protocol.json"
SIZES = (6_000, 12_000, 144_000, 1_000_000)  # 1 unit, large unit, 24-unit coin cap, stress
BANDS = (0.005, 0.01, 0.02)
TIME_EXIT_BP = 5.0   # protocol time_exit_slippage 0.0005
STRICT_BP = 15.0     # protocol strict_cross 0.0015
FIELDS = (["captured_utc", "book_utc", "coin", "bid", "ask", "mid", "spread_bp", "tick", "spread_ticks", "levels"]
          + [f"{s}_depth_{int(b * 1000)}pm_krw" for b in BANDS for s in ("bid", "ask")]
          + [f"{s}_slip_{n}_bp" for n in SIZES for s in ("sell", "buy")]
          + [f"sell_vs_bid_{n}_bp" for n in SIZES])


def fetch(coins: list[str]) -> list[dict]:
    url = "https://api.upbit.com/v1/orderbook?markets=" + ",".join(f"KRW-{c}" for c in coins)
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"accept": "application/json"})
            with urllib.request.urlopen(req, timeout=15) as r:
                return json.load(r)
        except Exception:
            if attempt == 4:
                raise
            time.sleep(1 + attempt)
    raise RuntimeError("unreachable")


def walk(levels: list[tuple[float, float]], krw: float) -> float | None:
    """Average fill price for `krw` of notional taken from `levels` (price, size); None if too thin."""
    left, qty = krw, 0.0
    for p, q in levels:
        take = min(left, p * q)
        qty += take / p
        left -= take
        if left <= 1e-9:
            return krw / qty
    return None


def metrics(book: dict, captured: str) -> dict:
    u = book["orderbook_units"]
    if not u:
        raise ValueError(f"{book['market']}: empty book")
    bids = [(x["bid_price"], x["bid_size"]) for x in u]
    asks = [(x["ask_price"], x["ask_size"]) for x in u]
    if not all(a >= b > 0 for (b, _), (a, _) in zip(bids, asks)):
        raise ValueError(f"{book['market']}: crossed or non-positive book")
    bid, ask = bids[0][0], asks[0][0]
    mid = (bid + ask) / 2
    gaps = [abs(bids[i - 1][0] - bids[i][0]) for i in range(1, len(bids))]
    tick = min((g for g in gaps if g > 0), default=None)
    row = dict(
        captured_utc=captured,
        book_utc=datetime.fromtimestamp(book["timestamp"] / 1000, timezone.utc).isoformat(timespec="seconds"),
        coin=book["market"].replace("KRW-", ""), bid=bid, ask=ask, mid=mid,
        spread_bp=round((ask - bid) / mid * 1e4, 3), tick=tick,
        spread_ticks=round((ask - bid) / tick) if tick else None, levels=len(u),
    )
    for b in BANDS:
        row[f"bid_depth_{int(b * 1000)}pm_krw"] = round(sum(p * q for p, q in bids if p >= mid * (1 - b)))
        row[f"ask_depth_{int(b * 1000)}pm_krw"] = round(sum(p * q for p, q in asks if p <= mid * (1 + b)))
    for n in SIZES:
        s, k = walk(bids, n), walk(asks, n)
        row[f"sell_slip_{n}_bp"] = round((mid - s) / mid * 1e4, 3) if s else None
        row[f"buy_slip_{n}_bp"] = round((k - mid) / mid * 1e4, 3) if k else None
        # Depth impact only (excludes the half spread): matters when the spread is tick-limited.
        row[f"sell_vs_bid_{n}_bp"] = round((bid - s) / bid * 1e4, 3) if s else None
    return row


def append(state: Path, rows: list[dict]) -> Path:
    d = state / "books"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{rows[0]['captured_utc'][:10]}.csv"
    new = not p.exists()
    with p.open("a", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        if new:
            w.writeheader()
        w.writerows(rows)
    return p


def q(xs: list[float], p: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, max(0, math.ceil(p * len(xs)) - 1))]


def summarize(state: Path) -> dict:
    per: dict[str, list[dict]] = {}
    for p in sorted((state / "books").glob("*.csv")):
        with p.open(newline="", encoding="utf8") as f:
            for r in csv.DictReader(f):
                per.setdefault(r["coin"], []).append(r)
    num = lambda r, k: float(r[k]) if r.get(k) not in (None, "") else None  # noqa: E731
    coins, times = {}, []
    for c, rs in sorted(per.items()):
        times += [r["captured_utc"] for r in rs]
        spread = [x for r in rs if (x := num(r, "spread_bp")) is not None]
        out = dict(n=len(rs), spread_bp=dict(median=q(spread, .5), p90=q(spread, .9), max=max(spread, default=None)),
                   over_strict_share=sum(x > STRICT_BP for x in spread) / len(spread) if spread else None,
                   depth_1pct_krw_median=q([num(r, "bid_depth_10pm_krw") + num(r, "ask_depth_10pm_krw") for r in rs], .5))
        for n in SIZES:
            sl = [num(r, f"sell_slip_{n}_bp") for r in rs]
            ok = [x for x in sl if x is not None]
            out[f"sell_slip_{n}"] = dict(median=q(ok, .5), p90=q(ok, .9), max=max(ok, default=None),
                                         over_time_exit_share=sum(x > TIME_EXIT_BP for x in ok) / len(ok) if ok else None,
                                         too_thin=sum(x is None for x in sl),
                                         vs_bid_median=q([x for r in rs if (x := num(r, f"sell_vs_bid_{n}_bp")) is not None], .5))
        coins[c] = out
    return dict(
        schema="kalman-books-summary/1", diagnostics_only=True,
        assumptions=dict(time_exit_slippage_bp=TIME_EXIT_BP, strict_cross_bp=STRICT_BP, sizes_krw=list(SIZES)),
        snapshots=len(times) // max(1, len(coins)), first_utc=min(times, default=None), last_utc=max(times, default=None),
        coins=coins,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--state", type=Path, required=True)
    a = ap.parse_args()
    coins = json.loads(PROTOCOL.read_text(encoding="utf8"))["coins"]
    captured = datetime.now(timezone.utc).isoformat(timespec="seconds")
    books = fetch(coins)
    got = {b["market"].replace("KRW-", ""): b for b in books}
    missing = [c for c in coins if c not in got]
    if missing:
        raise SystemExit(f"order book missing for {missing}")
    rows = [metrics(got[c], captured) for c in coins]
    p = append(a.state, rows)
    s = summarize(a.state)
    (a.state / "books" / "summary.json").write_text(json.dumps(s, indent=1), encoding="utf8")
    print(f"[books] {len(rows)} coins -> {p.name}; total snapshots {s['snapshots']}", flush=True)


if __name__ == "__main__":
    main()
