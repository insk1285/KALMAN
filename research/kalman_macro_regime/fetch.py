"""Download public data for the macro-regime study. No keys. Raw files stay outside the repository.

Usage: python fetch.py --data <dir outside the repo> [--end 2026-12-23T00:00:00Z]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

COINS = ["BTC", "ETH", "XRP", "SOL"]
FRED = ["DFEDTAR", "DFEDTARU", "DGS2", "DFII10", "NASDAQCOM"]
REPO = Path(__file__).resolve().parents[2]
GAP = 0.13  # seconds between Upbit requests over all threads (limit: 10 per second)
_lock, _next = threading.Lock(), [0.0]


def pace() -> None:
    with _lock:
        t = max(time.monotonic(), _next[0])
        _next[0] = t + GAP
    time.sleep(max(0.0, t - time.monotonic()))


def curl(url: str, out: Path) -> None:
    subprocess.run(["curl", "-sSf", "-m", "60", "--retry", "3", "-o", str(out), url], check=True)


def get(url: str, tries: int = 8) -> bytes:
    for i in range(tries):
        try:
            pace()
            with urllib.request.urlopen(url, timeout=30) as r:
                return r.read()
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))
    raise RuntimeError("unreachable")


def candles(coin: str, unit: str, end: datetime, out: Path) -> None:
    """Upbit candles, newest page first, written oldest first: utc,open,high,low,close."""
    rows, to = {}, end
    while True:
        url = f"https://api.upbit.com/v1/candles/{unit}?market=KRW-{coin}&count=200&to={to:%Y-%m-%dT%H:%M:%SZ}"
        page = json.loads(get(url))
        if not page:
            break
        for r in page:
            rows[r["candle_date_time_utc"]] = (r["opening_price"], r["high_price"], r["low_price"], r["trade_price"])
        oldest = datetime.fromisoformat(page[-1]["candle_date_time_utc"]).replace(tzinfo=timezone.utc)
        if oldest >= to:
            break
        to = oldest
    tmp = out.with_suffix(".part")
    with tmp.open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["utc", "open", "high", "low", "close"])
        for k in sorted(rows):
            w.writerow([k, *rows[k]])
    tmp.replace(out)
    print(out.name, len(rows), min(rows), max(rows), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--end", default="2026-12-23T00:00:00Z")
    a = ap.parse_args()
    root = Path(a.data).resolve()
    if root == REPO or REPO in root.parents:
        raise SystemExit("raw vendor data must stay outside the repository")
    root.mkdir(parents=True, exist_ok=True)
    end = datetime.fromisoformat(a.end.replace("Z", "+00:00"))
    with ThreadPoolExecutor(6) as ex:
        jobs = [ex.submit(curl, f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={x}", root / f"{x}.csv") for x in FRED]
        jobs.append(ex.submit(curl, "https://stablecoins.llama.fi/stablecoincharts/all", root / "stablecoins.json"))
        for j in jobs:
            j.result()
    todo = [("BTC", "days", root / "BTC_1d.csv")] + [(c, "minutes/10", root / f"{c}_10m.csv") for c in COINS]
    with ThreadPoolExecutor(5) as ex:
        for j in [ex.submit(candles, c, u, end, p) for c, u, p in todo if not p.exists()]:
            j.result()
    man = {p.name: {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
           for p in sorted(root.glob("*")) if p.suffix in (".csv", ".json") and p.name != "manifest.json"}
    (root / "manifest.json").write_text(json.dumps({"end": a.end, "files": man}, indent=1))


if __name__ == "__main__":
    main()
