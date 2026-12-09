"""KALMAN-MA: is bouncing off a moving average a persistent stock trait? See PROTOCOL.md.

Research only. Scores at t use only events whose 10-day outcomes matured by t.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "kalman_hv"))
import hv  # noqa: E402

DEV = ("2019-07-01", "2022-12-31")
HOLD = ("2023-01-01", "2026-08-31")
MAS = (20, 50, 200)
H = 10
LOOK = 756
PRIOR_N = 10
MIN_N = 3
SLOTS, W = 10, 0.10
COSTS = (10, 25)
ALPHA = 0.10 / 3


# ------------------------------------------------------------------ events and scores
def base_mask(f, member):
    C, V = f["Close"], f["Volume"]
    dv20 = (C * V).rolling(20, min_periods=20).median()
    return member & (C >= 5) & (dv20 >= 20e6)


def events(f, base, n):
    O, L, C = f["Open"], f["Low"], f["Close"]
    sma = C.rolling(n, min_periods=n).mean()
    above_prev5 = (C > sma).astype(float).shift(1).rolling(5, min_periods=5).sum() == 5
    rising = sma > sma.shift(10)
    ev = base & above_prev5 & rising & (L <= 1.005 * sma) & (C >= sma)
    y = C.shift(-H) / O.shift(-1) - 1
    return ev.fillna(False).astype(bool), y.where(ev), sma


def scores(ev, y):
    """Shrunk mean outcome of each stock's own matured events in [t-756, t-10]."""
    ym = y.where(ev).shift(H)
    em = ev.astype(float).shift(H)
    win = LOOK - H + 1
    S = ym.fillna(0.0).rolling(win, min_periods=1).sum()
    N = em.fillna(0.0).rolling(win, min_periods=1).sum()
    g = S.sum(axis=1) / N.sum(axis=1).replace(0, np.nan)
    sc = (S + PRIOR_N * g.to_numpy()[:, None]) / (N + PRIOR_N)
    return sc.where(N >= MIN_N), N


# ------------------------------------------------------------------ tests
def persistence(ev, y, sc, per):
    s, e = per
    q = sc.rank(axis=1, pct=True)
    rows = []
    for d in ev.loc[s:e].index:
        m = ev.loc[d] & sc.loc[d].notna() & y.loc[d].notna()
        if m.sum() == 0:
            continue
        for t in m[m].index:
            rows.append((d, sc.at[d, t], q.at[d, t], y.at[d, t]))
    df = pd.DataFrame(rows, columns=["date", "score", "q", "y"])
    if df.empty:
        return {"events": 0}
    df["month"] = df["date"].dt.to_period("M")
    top, bot = df[df["q"] > 0.8], df[df["q"] <= 0.2]
    mt = top.groupby("month")["y"].mean()
    mb = bot.groupby("month")["y"].mean()
    diff = (mt - mb).dropna()
    ics = df.groupby("month").apply(lambda g: g["score"].rank().corr(g["y"].rank()) if len(g) >= 5 else np.nan,
                                    include_groups=False).dropna()
    return {"events": int(len(df)), "events_top": int(len(top)), "events_bottom": int(len(bot)),
            "mean_y_all": round(float(df["y"].mean()), 5), "mean_y_top": round(float(top["y"].mean()), 5),
            "mean_y_bottom": round(float(bot["y"].mean()), 5),
            "top_minus_bottom_monthly": round(float(diff.mean()), 5), "months": int(len(diff)),
            "p_top_gt_bottom": block_boot_p(diff.to_numpy()),
            "mean_monthly_ic": round(float(ics.mean()), 4) if len(ics) else None,
            "ic_t": round(float(ics.mean() / ics.std() * math.sqrt(len(ics))), 2) if len(ics) > 2 else None}


def block_boot_p(x, block=6, draws=5000, seed=3):
    """One-sided p for mean(x) > 0."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    T = len(x)
    if T < 12:
        return None
    rng = np.random.default_rng(seed)
    stat, c = x.mean(), x - x.mean()
    nb = int(np.ceil(T / block))
    hits = 0
    for _ in range(draws):
        st = rng.integers(0, T, nb)
        ix = (st[:, None] + np.arange(block)[None, :]).ravel()[:T] % T
        hits += c[ix].mean() >= stat
    return float((hits + 1) / (draws + 1))


def simulate(f, cand, prio, exit_flag, cost_bp, start, end, max_hold=H):
    """Generic next-open entry/exit long-only slot simulator (lower prio = first)."""
    O, C = f["Open"].to_numpy(float), f["Close"].to_numpy(float)
    idx, cols = f["Close"].index, list(f["Close"].columns)
    cand, prio, xf = cand.to_numpy(bool), prio.to_numpy(float), exit_flag.to_numpy(bool)
    i0 = idx.searchsorted(pd.Timestamp(start))
    i1 = idx.searchsorted(pd.Timestamp(end), side="right")
    c = cost_bp / 1e4
    pos, rets, expo, trades = {}, [], [], []
    for i in range(max(i0, 1), len(idx)):
        r = 0.0
        for j in [j for j, p in pos.items() if p["exit_next"]]:
            p = pos.pop(j)
            px = O[i, j] if np.isfinite(O[i, j]) else p["last"]
            r += W * (px / p["last"] - 1) - W * c
            trades.append((idx[p["ei"]], idx[i], cols[j], px / p["epx"] - 1, p["held"]))
        if i < i1:
            free = SLOTS - len(pos)
            if free > 0:
                k = np.where(cand[i - 1])[0]
                pr = np.where(np.isfinite(prio[i - 1, k]), prio[i - 1, k], np.inf)
                for j in [j for j in k[np.argsort(pr, kind="stable")] if j not in pos][:free]:
                    if np.isfinite(O[i, j]):
                        pos[j] = {"ei": i, "epx": O[i, j], "last": O[i, j], "held": 0, "exit_next": False}
                        r -= W * c
        for j, p in list(pos.items()):
            px = C[i, j]
            if not np.isfinite(px):
                pos.pop(j)
                trades.append((idx[p["ei"]], idx[i], cols[j], p["last"] / p["epx"] - 1, p["held"]))
                r -= W * c
                continue
            r += W * (px / p["last"] - 1)
            p["last"], p["held"] = px, p["held"] + 1
            p["exit_next"] = bool(xf[i, j]) or p["held"] >= max_hold
        rets.append(r)
        expo.append(len(pos) * W)
        if i >= i1 and not pos:
            break
    daily = pd.DataFrame({"ret": rets, "expo": expo}, index=idx[max(i0, 1):max(i0, 1) + len(rets)])
    return daily, pd.DataFrame(trades, columns=["entry", "exit", "ticker", "gross", "held"])


def placebo(f, pool, tr, draws=1000, seed=11):
    if len(tr) < 20:
        return None
    O = f["Open"].to_numpy(float)
    idx = f["Close"].index
    pool = pool.to_numpy(bool)
    ei, xi = idx.get_indexer(tr["entry"]), idx.get_indexer(tr["exit"])
    rng = np.random.default_rng(seed)
    acts, sums = [], np.zeros(draws)
    for e, x, g in zip(ei, xi, tr["gross"].to_numpy()):
        p = np.where(pool[e - 1] & np.isfinite(O[e]) & np.isfinite(O[x]))[0]
        if not len(p):
            continue
        sums += (O[x, p] / O[e, p] - 1)[rng.integers(len(p), size=draws)]
        acts.append(g)
    if len(acts) < 20:
        return None
    return round(float((np.sum(sums / len(acts) >= np.mean(acts)) + 1) / (draws + 1)), 4)


def run_all(f, member, draws=1000):
    base = base_mask(f, member)
    C = f["Close"]
    dv = -(C * f["Volume"]).rolling(20, min_periods=20).median()
    rep = {}
    for n in MAS:
        ev, y, sma = events(f, base, n)
        sc, N = scores(ev, y)
        q = sc.rank(axis=1, pct=True)
        top = ev & (q > 0.8)
        xf = C < 0.97 * sma
        pool = base & (C > sma) & (sma > sma.shift(10))
        out = {"coverage_scored_stocks_per_day": round(float(sc.notna().sum(axis=1).loc[DEV[0]:].mean()), 1)}
        ok = True
        for pname, per in (("dev", DEV), ("hold", HOLD)):
            t1 = persistence(ev, y, sc, per)
            res = {"T1": t1}
            for label, cand, prio in (("top", top, -sc), ("all", ev, dv)):
                rr = {}
                for cb in COSTS:
                    d, tr = simulate(f, cand, prio, xf, cb, *per)
                    rr[f"{cb}bp"] = hv.perf(d["ret"])
                    rr["avg_exposure"] = round(float(d["expo"].mean()), 3)
                    if cb == COSTS[0]:
                        tr0 = tr
                rr.update(hv.trade_stats(tr0))
                if label == "top":
                    rr["placebo_p"] = placebo(f, pool, tr0, draws)
                res[label] = rr
            p1 = t1.get("p_top_gt_bottom")
            t1ok = t1.get("top_minus_bottom_monthly", -1) > 0 and p1 is not None and p1 < ALPHA
            sh_top = res["top"]["25bp"].get("sharpe", -9)
            sh_all = res["all"]["25bp"].get("sharpe", -9)
            t2ok = sh_top >= 0.5 and sh_top > sh_all
            res["T1_pass"], res["T2_pass"] = bool(t1ok), bool(t2ok)
            ok &= t1ok and t2ok
            out[pname] = res
        out["pass"] = bool(ok)
        rep[f"SMA{n}"] = out
    rep["passing"] = [k for k, v in rep.items() if isinstance(v, dict) and v.get("pass")]
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    f, member, spy, meta = hv.load_market(start="2015-01-01")
    rep = {"data": meta, "spy": {p: hv.perf(spy.pct_change().loc[s:e].dropna()) for p, (s, e) in
                                 (("dev", DEV), ("hold", HOLD))}, **run_all(f, member)}
    text = json.dumps(rep, indent=1, default=str)
    print("KALMAN_MA_BEGIN"); print(text); print("KALMAN_MA_END")
    if a.out:
        open(a.out, "w").write(text)


if __name__ == "__main__":
    main()
