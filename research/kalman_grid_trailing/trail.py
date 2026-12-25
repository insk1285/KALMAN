"""Compare a grid that trails the price upwards with G2. Rules are frozen in PROTOCOL.md. Research only, no orders.

Usage: python trail.py --data <dir written by kalman_macro_regime/fetch.py> --out results.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
MACRO = HERE.parent / "kalman_macro_regime"
sys.path[:0] = [str(MACRO), str(HERE.parent / "kalman_grid_variants")]
from compare import pct  # noqa: E402
from study import COINS, block_boot_p, epoch  # noqa: E402

PROTOCOL_SHA = "3b3afa80a8122c20526aa5a5a6bcaee1f2f41547e3c5aa0f8688bb8ecec26ede"
STEP, LEVELS, UNIT, FEE, CAPITAL, DAYS, DEPOSIT = 0.03, 10, 20_000.0, 0.0005, 250_000.0, 90, 0.03 * 90 / 365
VARIANTS = {"G2": None, "T3": 0.03, "T6": 0.06}


def ladder(H, L, a, first, last):
    """Trade one empty ladder anchored at `a` over candles first..last. Returns events and final quantity."""
    ev, left = [], 0.0
    h, w = H[first:last + 1], L[first:last + 1]
    for k in range(1, LEVELS + 1):
        lo, hi = a * (1 - STEP * k), a * (1 - STEP * (k - 1))
        dn = np.flatnonzero(w < lo)
        if not len(dn):
            break  # deeper steps cannot fill either
        up, t, on, q = np.flatnonzero(h > hi), 0, False, UNIT / lo
        while True:
            x = up if on else dn
            p = np.searchsorted(x, t)
            if p == len(x):
                break
            t = int(x[p]) + 1  # the next order is placed at this candle's close
            ev.append((first + t, -q, q * hi * (1 - FEE)) if on else (first + t, q, -UNIT * (1 + FEE)))
            on = not on
        left += q if on else 0.0
    return ev, left


def window(a, H, L, C, move):
    """One 90-day run from start price `a`: return, exposure, holding, sells, moves."""
    n, ev, first, moves = len(C), [], 0, 0
    while True:
        part = None
        if move is not None:
            for t in np.flatnonzero(C[first:n - 1] >= a * (1 + move)) + first:
                e, left = ladder(H, L, a, first, t)
                if left == 0:
                    part = (int(t), e)
                    break
        if part is None:
            e, left = ladder(H, L, a, first, n - 1)
            ev += e
            break
        ev += part[1]
        first, a, moves = part[0] + 1, C[part[0]], moves + 1
    ev.sort(key=lambda x: x[0])
    cash = CAPITAL + sum(x[2] for x in ev)
    q = np.cumsum([0.0] + [x[1] for x in ev])
    inv = q[np.searchsorted([x[0] for x in ev], np.arange(n), side="right")]
    inv = np.where(inv * C < 1.0, 0.0, inv)
    return (cash + left * C[-1] * (1 - FEE)) / CAPITAL - 1, (inv * C).mean() / CAPITAL, (inv > 0).mean(), sum(x[1] < 0 for x in ev), moves


KEYS = ("ret", "exposure", "holding", "sells", "moves", "coin")


def simulate(utc, o, h, l, c, starts, move):
    out = {k: np.full(len(starts), np.nan) for k in KEYS}
    for s, t0 in enumerate(starts):
        i, j = np.searchsorted(utc, [t0, t0 + DAYS * 86400])
        if i >= len(utc) or utc[i] >= t0 + 86400 or utc[-1] + 600 < t0 + DAYS * 86400:
            continue
        for k, v in zip(KEYS, (*window(o[i], h[i:j], l[i:j], c[i:j], move), c[j - 1] / o[i] - 1)):
            out[k][s] = v
    return out


def run_coin(args):
    path, starts = args
    d = pd.read_csv(path)
    x = [d[k].to_numpy(float) for k in ("open", "high", "low", "close")]
    utc = epoch(pd.to_datetime(d["utc"]))
    return {n: simulate(utc, *x, starts, m) for n, m in VARIANTS.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if hashlib.sha256((HERE / "PROTOCOL.md").read_bytes()).hexdigest() != PROTOCOL_SHA:
        raise SystemExit("PROTOCOL.md changed after it was frozen")
    old = json.loads((MACRO / "results_grid.json").read_text(encoding="utf-8"))
    files = {c: Path(a.data) / f"{c}_10m.csv" for c in COINS}
    for p in files.values():
        if hashlib.sha256(p.read_bytes()).hexdigest() != old["data"][p.name]:
            raise SystemExit(f"{p.name} is not the file used by kalman_macro_regime")
    st = pd.date_range(old["GA"]["first"], old["GA"]["last"], freq="7D")
    with ProcessPoolExecutor(4) as ex:
        sims = dict(zip(COINS, ex.map(run_coin, [(files[c], epoch(st)) for c in COINS])))
    R = {n: np.array([sims[c][n]["ret"] for c in COINS]) for n in VARIANTS}
    port = {n: np.nanmean(r, 0) for n, r in R.items()}
    base = port["G2"]
    if (len(st), pct(base.mean()), pct(np.quantile(base, .05))) != (old["GA"]["starts"], old["GA"]["all_mean_pct"], old["GA"]["all_p5_pct"]):
        raise SystemExit("G2 does not reproduce the macro regime study")
    coin = np.array([sims[c]["G2"]["coin"] for c in COINS])
    half, res = len(st) // 2, {"protocol_sha256": PROTOCOL_SHA, "starts": len(st), "variants": {}}
    for n in VARIANTS:
        x, r = port[n], R[n]
        cat = lambda k: float(np.nanmean([sims[c][n][k] for c in COINS]))  # noqa: E731
        q = {"mean_pct": pct(x.mean()), "median_pct": pct(np.median(x)), "p5_pct": pct(np.quantile(x, .05)), "worst_pct": pct(x.min()),
             "loss_share": round(float((x < 0).mean()), 2), "beat_deposit_share": round(float((x > DEPOSIT).mean()), 2),
             "exposure_pct": pct(cat("exposure"), 1), "holding_pct": pct(cat("holding"), 1), "sells": round(cat("sells"), 1), "moves": round(cat("moves"), 1),
             "coins_pct": {c: pct(np.nanmean(r[i])) for i, c in enumerate(COINS)},
             "by_coin_move_pct": {k: pct(np.nanmean(r[m])) for k, m in (("fell_10", coin < -.1), ("between", np.abs(coin) <= .1), ("rose_10", coin > .1))},
             "halves_pct": [pct(x[:half].mean()), pct(x[half:].mean())]}
        if n != "G2":
            g = x - base
            bb = block_boot_p(g, 26)
            cg = {c: pct(np.nanmean(r[i] - R["G2"][i]), 3) for i, c in enumerate(COINS)}
            chk = {"gain": bool(bb["mean"] > 0 and bb["p"] < .025), "both_halves": bool(g[:half].mean() > 0 and g[half:].mean() > 0),
                   "p5_not_lower": bool(np.quantile(x, .05) >= np.quantile(base, .05)), "coins": sum(v > 0 for v in cg.values()) >= 3,
                   "above_deposit": bool(x.mean() > DEPOSIT)}
            q |= {"gain_pct": pct(bb["mean"], 3), "gain_p": bb["p"], "gain_ci90_pct": [pct(v, 3) for v in bb["ci90"]],
                  "gain_halves_pct": [pct(g[:half].mean(), 3), pct(g[half:].mean(), 3)], "gain_coins_pct": cg, "checks": chk, "pass": all(chk.values())}
        res["variants"][n] = q
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
