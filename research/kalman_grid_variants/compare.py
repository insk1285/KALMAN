"""Compare grid variants with G2. Rules and pass marks are frozen in PROTOCOL.md. Research only, no orders.

Usage: python compare.py --data <dir written by kalman_macro_regime/fetch.py> --out results.json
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
sys.path.insert(0, str(MACRO))
from study import COINS, block_boot_p, epoch  # noqa: E402

PROTOCOL_SHA = "9c768718bd6f31c59d417693a09efe51c142cc452735cfe07bfcf79629fa28c8"
FEE, SLIP, CAPITAL, DAYS, DEPOSIT = 0.0005, 0.0005, 250_000.0, 90, 0.03 * 90 / 365


def ladder(step: float, below: int, above: int, unit: float) -> dict:
    """Steps as multiples of the start price; the `above` steps are bought at the start."""
    k = np.arange(1, below + 1)
    j = np.arange(1, above + 1)
    return {"lo": np.r_[1 - step * k, 1 + step * (j - 1)], "hi": np.r_[1 - step * (k - 1), 1 + step * j],
            "pre": np.r_[np.zeros(below, bool), np.ones(above, bool)], "unit": unit}


VARIANTS = {"G2": ladder(.03, 10, 0, 20_000.0), "HALF": ladder(.03, 5, 5, 20_000.0),
            "N10": ladder(.02, 10, 0, 20_000.0), "N15": ladder(.02, 15, 0, 200_000.0 / 15)}


def simulate(utc, o, h, l, c, starts, v: dict) -> dict[str, np.ndarray]:
    """90-day return, mean share in coins, share of time holding, sells and coin return per start."""
    S, L = len(starts), len(v["lo"])
    out = {k: np.full(S, np.nan) for k in ("ret", "exposure", "holding", "sells", "coin")}
    unit = v["unit"]
    for s in range(S):
        i, j = np.searchsorted(utc, [starts[s], starts[s] + DAYS * 86400])
        if i >= len(utc) or utc[i] >= starts[s] + 86400 or utc[-1] + 600 < starts[s] + DAYS * 86400:
            continue
        a = o[i]
        lo, hi = a * v["lo"], a * v["hi"]
        held = v["pre"].copy()
        qty = np.where(held, unit / (a * (1 + SLIP)), 0.0)
        cash = CAPITAL - held.sum() * unit * (1 + FEE)
        H, W, C = h[i:j], l[i:j], c[i:j]
        n = j - i
        # Next candle where each step can act, found by scanning only candles that cross its price.
        change_t, change_q = [0], [qty.sum()]
        events = []
        sells = 0
        for k in range(L):
            up, dn = np.flatnonzero(H > hi[k]), np.flatnonzero(W < lo[k])
            t, on, q = 0, bool(held[k]), qty[k]
            while True:
                x = up if on else dn
                p = np.searchsorted(x, t)
                if p == len(x):
                    break
                t = int(x[p]) + 1  # placed at this candle's close: eligible from the next one
                if on:
                    cash += q * hi[k] * (1 - FEE)
                    sells += 1
                    events.append((t, -q, -1))
                else:
                    q = unit / lo[k]
                    cash -= unit * (1 + FEE)
                    events.append((t, q, 1))
                on = not on
            held[k], qty[k] = on, q if on else 0.0
        events.sort(key=lambda e: e[0])
        for t, q, _ in events:
            change_t.append(t)
            change_q.append(change_q[-1] + q)
        idx = np.searchsorted(change_t, np.arange(n), side="right") - 1
        inv = np.maximum(np.array(change_q)[idx], 0)
        inv[inv < 1e-9 * unit / a] = 0
        out["ret"][s] = (cash + qty.sum() * C[-1] * (1 - FEE)) / CAPITAL - 1
        out["exposure"][s] = (inv * C).mean() / CAPITAL
        out["holding"][s] = (inv > 0).mean()
        out["sells"][s] = sells
        out["coin"][s] = C[-1] / a - 1
    return out


def run_coin(args):
    path, starts = args
    d = pd.read_csv(path)
    x = [d[k].to_numpy(float) for k in ("open", "high", "low", "close")]
    utc = epoch(pd.to_datetime(d["utc"]))
    return {name: simulate(utc, *x, starts, v) for name, v in VARIANTS.items()}


def pct(x, n=2):
    return round(float(x) * 100, n)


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
        cat = lambda k: np.nanmean([sims[c][n][k] for c in COINS])  # noqa: E731
        q = {"mean_pct": pct(x.mean()), "median_pct": pct(np.median(x)), "p5_pct": pct(np.quantile(x, .05)), "worst_pct": pct(x.min()),
             "loss_share": round(float((x < 0).mean()), 2), "beat_deposit_share": round(float((x > DEPOSIT).mean()), 2),
             "exposure_pct": pct(cat("exposure"), 1), "holding_pct": pct(cat("holding"), 1), "sells": round(float(cat("sells")), 1),
             "coins_pct": {c: pct(np.nanmean(r[i])) for i, c in enumerate(COINS)},
             "by_coin_move_pct": {k: pct(np.nanmean(r[m])) for k, m in (("fell_10", coin < -.1), ("between", np.abs(coin) <= .1), ("rose_10", coin > .1))},
             "halves_pct": [pct(x[:half].mean()), pct(x[half:].mean())]}
        if n != "G2":
            g = x - base
            bb = block_boot_p(g, 26)
            cg = {c: pct(np.nanmean(r[i] - R["G2"][i]), 3) for i, c in enumerate(COINS)}
            chk = {"gain": bb["mean"] > 0 and bb["p"] < .05 / 3, "both_halves": bool(g[:half].mean() > 0 and g[half:].mean() > 0),
                   "p5_not_lower": bool(np.quantile(x, .05) >= np.quantile(base, .05)), "coins": sum(v > 0 for v in cg.values()) >= 3,
                   "above_deposit": bool(x.mean() > DEPOSIT)}
            q |= {"gain_pct": pct(bb["mean"], 3), "gain_p": bb["p"], "gain_ci90_pct": [pct(v, 3) for v in bb["ci90"]],
                  "gain_halves_pct": [pct(g[:half].mean(), 3), pct(g[half:].mean(), 3)], "gain_coins_pct": cg, "checks": chk, "pass": all(chk.values())}
        res["variants"][n] = q
    hold = np.nanmean(.8 * coin, 0)
    res["hold_200k"] = {"mean_pct": pct(hold.mean()), "median_pct": pct(np.median(hold)), "p5_pct": pct(np.quantile(hold, .05)), "worst_pct": pct(hold.min()),
                        "loss_share": round(float((hold < 0).mean()), 2), "halves_pct": [pct(hold[:half].mean()), pct(hold[half:].mean())]}
    ok = np.isfinite(coin)
    res["coin_moves"] = {"fell_10": round(float((coin[ok] < -.1).mean()), 2), "between": round(float((np.abs(coin[ok]) <= .1).mean()), 2),
                         "rose_10": round(float((coin[ok] > .1).mean()), 2)}
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
