"""Daily market regime record, for information only. No strategy reads it; no keys, no orders.

Definitions come from research/kalman_macro_regime/PROTOCOL.md. Day t uses values dated t-1 or earlier.
Sources: Upbit BTC daily closes, New York Fed (target range), US Treasury (2-year par yield).

State (under --state):
  regime/history.csv   one row per UTC day since START; past rows are never rewritten
  regime/summary.json  what the KALMAN app shows

Usage: python regime.py --state <dir>
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import statistics as st
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

START = date(2026, 12, 14)  # first day of the paper grids
D = timedelta(days=1)
FIELDS = ["day", "trend", "btc_close", "sma200", "dist_pct", "vol20_pct", "rate_dir", "rate_streak",
          "days_since_first", "days_since_last", "rate_cum", "holding", "target_upper", "us2y", "gap", "gap_chg63"]
RATE_FIELDS = FIELDS[6:]


def fetch(url: str) -> bytes:
    for i in range(3):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                return r.read()
        except OSError:
            if i == 2:
                raise
            time.sleep(1 + i)
    raise RuntimeError("unreachable")


def btc_closes(today: date) -> dict[date, float]:
    """Completed daily closes, about 400 days."""
    out: dict[date, float] = {}
    to = today
    for _ in range(2):
        rows = json.loads(fetch(f"https://api.upbit.com/v1/candles/days?market=KRW-BTC&count=200&to={to}T00:00:00Z"))
        for r in rows:
            out[date.fromisoformat(r["candle_date_time_utc"][:10])] = float(r["trade_price"])
        to = min(out)
        time.sleep(0.15)
    return {d: v for d, v in out.items() if d < today}


def fed_target(today: date) -> dict[date, float]:
    u = f"https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json?startDate=2015-01-01&endDate={today}"
    return {date.fromisoformat(r["effectiveDate"]): float(r["targetRateTo"])
            for r in json.loads(fetch(u))["refRates"] if r.get("targetRateTo") is not None}


def parse_treasury(text: str) -> dict[date, float]:
    return {datetime.strptime(r["Date"], "%m/%d/%Y").date(): float(r["2 Yr"])
            for r in csv.DictReader(io.StringIO(text)) if r.get("2 Yr")}


def us2y(today: date) -> dict[date, float]:
    out: dict[date, float] = {}
    for y in (START.year, *range(START.year + 1, today.year + 1)):
        u = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
             f"{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&_format=csv")
        out.update(parse_treasury(fetch(u).decode("utf-8-sig")))
    return out


def trend_row(day: date, closes: dict[date, float]) -> dict:
    days = [day - D * i for i in range(220, 0, -1)]
    gone = [d for d in days if d not in closes]
    if gone:
        raise ValueError(f"BTC daily close missing for {gone[0]}")
    p = [closes[d] for d in days]
    sma, before = st.fmean(p[-200:]), st.fmean(p[:200])
    trend = "UP" if p[-1] > sma > before else "DOWN" if p[-1] < sma < before else "SIDE"
    r = [math.log(b / a) for a, b in zip(p[-21:], p[-20:])]
    return {"day": day.isoformat(), "trend": trend, "btc_close": p[-1], "sma200": round(sma),
            "dist_pct": round((p[-1] / sma - 1) * 100, 2), "vol20_pct": round(st.stdev(r) * math.sqrt(365) * 100, 1)}


def rate_row(day: date, target: dict[date, float], y2: dict[date, float]) -> dict:
    ds = sorted(d for d in target if d < day)
    direction = streak = 0
    first = last = None
    cum = 0.0
    for a, b in zip(ds, ds[1:]):
        x = target[b] - target[a]
        if abs(x) < 1e-9:
            continue
        s = 1 if x > 0 else -1
        if s == direction:
            streak, cum = streak + 1, cum + x
        else:
            direction, streak, cum, first = s, 1, x, b
        last = b
    if first is None or last is None:
        raise ValueError("no Fed target change in the history")
    ys = sorted(d for d in y2 if d < day)
    if len(ys) < 64 or (day - ys[-1]).days > 7 or (day - ds[-1]).days > 7:
        raise ValueError("rate data is stale or too short")

    def gap(d: date) -> float:
        return y2[d] - (target[max(t for t in ds if t <= d)] - 0.125)

    return {"rate_dir": direction, "rate_streak": streak, "days_since_first": (day - first).days,
            "days_since_last": (day - last).days, "rate_cum": round(cum, 2), "holding": int((day - last).days > 180),
            "target_upper": target[ds[-1]], "us2y": y2[ys[-1]], "gap": round(gap(ys[-1]), 3),
            "gap_chg63": round(gap(ys[-1]) - gap(ys[-64]), 3)}


def update(rows: list[dict], today: date, closes: dict, target: dict | None, y2: dict | None) -> tuple[list[dict], str | None]:
    """Add missing days up to today. A row changes only to fill rate fields that were never recorded."""
    have = {r["day"]: r for r in rows}
    err = None
    d = START
    while d <= today:
        k = d.isoformat()
        if k not in have:
            have[k] = {**trend_row(d, closes), **{f: "" for f in RATE_FIELDS}}
        if have[k]["rate_dir"] == "" and target and y2:
            try:
                have[k].update(rate_row(d, target, y2))
            except ValueError as e:
                err = str(e)
        d += D
    return [have[k] for k in sorted(have)], err


def summarize(rows: list[dict], now: datetime, error: str | None) -> dict:
    def typed(r: dict) -> dict:
        return {k: (v if k in ("day", "trend") else None if v == "" else float(v)) for k, v in r.items()}

    t = [typed(r) for r in rows]
    n = 0
    for r in reversed(t):
        if r["trend"] != t[-1]["trend"]:
            break
        n += 1
    return {"schema": "kalman-regime/1", "information_only": True, "updated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "since": rows[0]["day"], "today": t[-1], "trend_days": n,
            "counts": {k: sum(r["trend"] == k for r in t) for k in ("UP", "SIDE", "DOWN")},
            "recent": [{"day": r["day"], "trend": r["trend"]} for r in t[-90:]], "error": error}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    root = Path(ap.parse_args().state) / "regime"
    root.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    today = now.date()
    hp, sp = root / "history.csv", root / "summary.json"
    rows = list(csv.DictReader(hp.open(encoding="utf-8"))) if hp.exists() else []
    if sp.exists() and rows and rows[-1]["day"] == today.isoformat() and all(r["rate_dir"] != "" for r in rows):
        print(f"[regime] {today} already recorded")
        return
    error = None
    target = y2 = None
    try:
        target, y2 = fed_target(today), us2y(today)
    except Exception as e:  # noqa: BLE001 - the trend is still worth recording; the next run retries
        error = f"rates: {type(e).__name__}"
    rows, late = update(rows, today, btc_closes(today), target, y2)
    with hp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    sp.write_text(json.dumps(summarize(rows, now, error or late), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[regime] {today} {rows[-1]} error={error or late}")


if __name__ == "__main__":
    main()
