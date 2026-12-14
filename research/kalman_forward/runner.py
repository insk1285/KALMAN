"""Scheduled driver for the frozen G137.1 prospective paper engine.

Paper only: no exchange keys, no orders. The decision engine, model and protocol are
NOT modified. This file only automates what docs/G143_G146.md describes as a manual
capture, for an unattended hourly run:

  1. Rebuild the historical workspace from Upbit public candles, accepting a file only if
     its SHA-256 equals research/kalman_crypto/docs/data_manifest.csv (byte-exact).
  2. Restore the persisted state (paper bundle + post-cutoff candles) from --state.
  3. Run the frozen tests, then `grid_g144_recovery.py --capture` (fail-closed on gaps,
     conflicts or changed code/model hashes; no candle is synthesized).
  4. Persist the new state and export kalman_paper_state.json for the KALMAN web app.

Usage: python runner.py --state <dir> [--work <dir>] [--hist <dir>] [--skip-tests]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
CRYPTO = HERE.parent / "kalman_crypto"
PROTOCOL = CRYPTO / "models" / "grid_g137_protocol.json"
MANIFEST = CRYPTO / "docs" / "data_manifest.csv"
H = timedelta(hours=1)
TOTAL = 7_200_000.0
STATE_SCHEMA = "kalman-paper-state/1"


def log(*a: object) -> None:
    print("[forward]", *a, flush=True)


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- historical base
def base_file(coin: str) -> str:
    # Same mapping as grid_order_v4.fn: the first five coins use the 465-day files.
    return f"{coin}_60m_465d.csv" if coin in ("BTC", "ETH", "XRP", "SOL", "DOGE") else f"{coin}_order_external_60m.csv"


def manifest() -> dict[str, dict[str, str]]:
    with MANIFEST.open(newline="", encoding="utf8") as f:
        return {r["filename"]: r for r in csv.DictReader(f)}


def upbit_hours(coin: str, first: datetime, end: datetime) -> dict[datetime, tuple]:
    """Completed hourly candles in [first, end), paginated backwards with exclusive `to`."""
    out: dict[datetime, tuple] = {}
    cursor = end
    while cursor > first:
        url = (f"https://api.upbit.com/v1/candles/minutes/60?market=KRW-{coin}&count=200"
               f"&to={cursor.isoformat()}Z")
        for attempt in range(6):
            try:
                req = urllib.request.Request(url, headers={"accept": "application/json"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    page = json.load(r)
                break
            except Exception as e:  # 429/5xx/network: back off, then fail closed
                if attempt == 5:
                    raise RuntimeError(f"Upbit unavailable for {coin}: {e}") from e
                time.sleep(1.0 + attempt)
        if not page:
            break
        for x in page:
            if x["market"] != f"KRW-{coin}" or x["unit"] != 60:
                raise ValueError("wrong market or interval")
            t = datetime.fromisoformat(x["candle_date_time_utc"])
            if first <= t < end:
                out[t] = (t, float(x["opening_price"]), float(x["high_price"]), float(x["low_price"]),
                          float(x["trade_price"]), float(x["candle_acc_trade_volume"]))
        nxt = min(datetime.fromisoformat(x["candle_date_time_utc"]) for x in page)
        if nxt >= cursor:
            raise ValueError("pagination did not advance")
        cursor = nxt
        time.sleep(0.15)
    return out


def render(rows: list[tuple], newline: str) -> bytes:
    lines = ["time,open,high,low,close,volume"]
    for t, *v in rows:
        lines.append(",".join([t.isoformat(), *map(repr, v)]))
    return (newline.join(lines) + newline).encode("utf8")


def ensure_history(coins: list[str], hist: Path) -> None:
    """Download each base file unless an identical (hash-verified) copy is already cached."""
    hist.mkdir(parents=True, exist_ok=True)
    man = manifest()
    for coin in coins:
        name = base_file(coin)
        want = man[name]
        p = hist / name
        if p.exists() and sha(p.read_bytes()) == want["sha256"]:
            continue
        first = datetime.fromisoformat(want["first_utc"])
        end = datetime.fromisoformat(want["last_utc"]) + H
        rows = [v for _, v in sorted(upbit_hours(coin, first, end).items())]
        # The research files were written with CRLF line endings.
        data = render(rows, "\r\n")
        if sha(data) != want["sha256"]:
            raise ValueError(f"{name}: rebuilt file does not match manifest hash "
                             f"(rows {len(rows)} vs {want['rows']}); refusing to run")
        p.write_bytes(data)
        log(f"verified {name} ({len(rows)} rows)")


# ---------------------------------------------------------------- state round trip
def read_rows(p: Path) -> list[list[str]]:
    with p.open(newline="", encoding="utf8") as f:
        r = list(csv.reader(f))
    return r[1:]


def restore(state: Path, work: Path, coins: list[str]) -> None:
    for name in ("g138_paper_bundle.json", "g138_paper_bundle.backup.json"):
        if (state / name).exists():
            shutil.copyfile(state / name, work / name)
    post = state / "post"
    if not post.exists():
        return
    for coin in coins:
        extra = post / f"{coin}.csv"
        if not extra.exists():
            continue
        base = read_rows(work / base_file(coin))
        seen = {r[0] for r in base}
        rows = base + [r for r in read_rows(extra) if r[0] not in seen]
        rows.sort(key=lambda r: r[0])
        with (work / f"{coin}_g138_hourly.csv").open("w", newline="", encoding="utf8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["time", "open", "high", "low", "close", "volume"])
            w.writerows(rows)


def persist(state: Path, work: Path, coins: list[str], cutoff: datetime) -> None:
    for name in ("g138_paper_bundle.json", "g138_paper_bundle.backup.json", "grid_g143_capture_summary.json"):
        if (work / name).exists():
            shutil.copyfile(work / name, state / name)
    post = state / "post"
    post.mkdir(parents=True, exist_ok=True)
    for coin in coins:
        src = work / f"{coin}_g138_hourly.csv"
        if not src.exists():
            continue
        rows = [r for r in read_rows(src) if datetime.fromisoformat(r[0]) >= cutoff]
        with (post / f"{coin}.csv").open("w", newline="", encoding="utf8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["time", "open", "high", "low", "close", "volume"])
            w.writerows(rows)


# ---------------------------------------------------------------- app export
def export(bundle: dict, summary: dict, cfg: dict) -> dict:
    """Translate the frozen bundle into the web app's paper-state schema."""
    accounts, lots, fills = [], [], []
    for rule in cfg["rules"]:
        wrapped = bundle["payload"]["accounts"].get(rule)
        if wrapped is None:
            accounts.append(dict(rule=rule, cash_krw=TOTAL, cost_krw=0.0, realized_krw=0.0,
                                 open_orders=0, fills=0, equity_krw=TOTAL, bars=0))
            continue
        p = wrapped["payload"]
        books = p["books"]
        # Total cash = TOTAL + every ledger cash delta (asserted by grid_g130_paper.main).
        cash_total = TOTAL + sum(e["cash_delta"] for e in p["ledger"])
        cost = sum(b["cost"] for b in books.values())
        realized = sum(b["real"] for b in books.values())
        held = 0
        for coin, b in books.items():
            for slot, z in b["held"].items():
                bid, sell, qty, debit, units, entry = z
                held += 1
                lot = dict(rule=rule, coin=coin, entry_utc=entry + "Z", entry_price=bid, qty=qty,
                           cost_krw=debit, units=units, reason="model_admission", status="filled")
                if rule != "hold72":  # hold72 has no price target, only the 72h time exit
                    lot["target_price"] = sell
                lots.append(lot)
        for e in p["ledger"][-60:]:
            fills.append({**e, "rule": rule, "time": e["time"] + "Z", "entry": e["entry"] + "Z"})
        s = summary.get("accounts", {}).get(rule, {})
        accounts.append(dict(
            rule=rule, cash_krw=cash_total, cost_krw=cost, realized_krw=realized, open_orders=held,
            fills=sum(1 for e in p["ledger"] if e["side"] == "buy"), equity_krw=p["nav"],
            bars=p["bars"], mdd_pct=s.get("mdd", 100 * p["mdd"]), liq_ret_pct=s.get("liq_ret"),
            cycles=s.get("cycles"),
        ))
    fills.sort(key=lambda e: e["time"], reverse=True)
    bars = max((a["bars"] for a in accounts), default=0)
    return dict(
        schema=STATE_SCHEMA,
        paper_only=True,
        actual_orders=0,
        protocol_version=cfg["version"],
        prospective_start_utc=cfg["prospective_start_utc"],
        scored_hours=bars,
        updated_utc=summary.get("asof_utc"),
        capture_end_exclusive_utc=summary.get("capture_end_exclusive_utc"),
        accounts=accounts,
        open_lots=sorted(lots, key=lambda l: l["entry_utc"]),
        recent_fills=fills[:100],
        engine=dict(wrapper="grid_g144_recovery.py --capture", runner="research/kalman_forward/runner.py",
                    protocol_digest=summary.get("protocol")),
    )


# ---------------------------------------------------------------- main
def run(cmd: list[str], cwd: Path) -> str:
    env = {**os.environ, "KALMAN_CRYPTO_WORKDIR": str(cwd), "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf8")
    sys.stdout.write(r.stdout)
    sys.stderr.write(r.stderr)
    if r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {' '.join(cmd)}")
    return r.stdout


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--state", type=Path, required=True, help="persisted state directory (state branch checkout)")
    ap.add_argument("--work", type=Path, default=CRYPTO / ".work-forward")
    ap.add_argument("--hist", type=Path, default=HERE / ".hist", help="verified historical base cache")
    ap.add_argument("--skip-tests", action="store_true")
    a = ap.parse_args()
    cfg = json.loads(PROTOCOL.read_text(encoding="utf8"))
    coins = cfg["coins"]
    state, work = a.state.resolve(), a.work.resolve()
    state.mkdir(parents=True, exist_ok=True)

    ensure_history(coins, a.hist.resolve())
    if work.exists():
        shutil.rmtree(work)  # fresh workspace each run; state comes only from --state
    run([sys.executable, str(CRYPTO / "prepare_workspace.py"), "--workdir", str(work),
         "--data-dir", str(a.hist.resolve())], CRYPTO)
    restore(state, work, coins)
    if not a.skip_tests:
        run([sys.executable, "grid_g138_forward.py", "--test"], work)
        run([sys.executable, "grid_g144_recovery.py", "--test"], work)
    run([sys.executable, "grid_g144_recovery.py", "--capture"], work)

    cutoff = datetime.fromisoformat(cfg["historical_cutoff_utc"]).astimezone(timezone.utc).replace(tzinfo=None)
    persist(state, work, coins, cutoff)
    bundle = json.loads((state / "g138_paper_bundle.json").read_text(encoding="utf8"))
    summary = json.loads((state / "grid_g143_capture_summary.json").read_text(encoding="utf8"))
    out = export(bundle, summary, cfg)
    (state / "kalman_paper_state.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf8")
    with (state / "runs.jsonl").open("a", encoding="utf8") as f:
        f.write(json.dumps(dict(asof_utc=summary.get("asof_utc"), scored_hours=out["scored_hours"],
                                added=summary.get("scored_common_hours_added"),
                                new_rows=summary.get("new_hourly_rows"))) + "\n")
    log(f"scored_hours={out['scored_hours']} open_lots={len(out['open_lots'])} fills={len(out['recent_fills'])}")


if __name__ == "__main__":
    main()
