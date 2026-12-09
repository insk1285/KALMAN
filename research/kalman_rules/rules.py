"""KALMAN-RULES: entry x exit grid for MA and RSI rules on SPY and S&P 500 stocks. See PROTOCOL.md.

Research only. Signals at close t, fills at the open of t+1.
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
sys.path.insert(0, os.path.join(HERE, "..", "kalman_ma"))

ENTRIES = ["x50", "x200", "g20_100", "g50_200", "rsi2_10", "rsi14_30", "rsi14_x50", "brk20"]
EXITS = ["hold5", "hold20", "sma5", "rsi2_70", "below50", "trail", "tp_sl"]
MAXHOLD = 60
MARKETS = {
    "A_spy": {"dev": ("2010-01-01", None), "hold": ("1994-01-01", "2009-12-31"), "costs": (0, 5), "main": 5},
    "B_stocks": {"dev": ("2018-01-01", "2022-12-31"), "hold": ("2023-01-01", "2026-08-31"), "costs": (10, 25), "main": 25},
}


# ------------------------------------------------------------------ indicators
def rsi(C, n):
    d = C.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    out = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    return out.where(dn > 0, 100.0)


def indicators(f):
    O, H, L, C = (f[k] for k in ("Open", "High", "Low", "Close"))
    sma = {n: C.rolling(n, min_periods=n).mean() for n in (5, 20, 50, 100, 200)}
    tr = pd.concat({"a": H - L, "b": (H - C.shift()).abs(), "c": (L - C.shift()).abs()}).groupby(level=1).max()
    tr = tr.reindex(C.index)
    atr = tr.ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    return {"C": C, "sma": sma, "rsi2": rsi(C, 2), "rsi14": rsi(C, 14), "atr": atr}


def cross_up(a, b):
    return (a > b) & (a.shift(1) <= b.shift(1))


def entry_signal(I, e):
    C, s = I["C"], I["sma"]
    up200 = C > s[200]
    if e == "x50":
        x = cross_up(C, s[50])
    elif e == "x200":
        x = cross_up(C, s[200])
    elif e == "g20_100":
        x = cross_up(s[20], s[100])
    elif e == "g50_200":
        x = cross_up(s[50], s[200])
    elif e == "rsi2_10":
        x = (I["rsi2"] < 10) & (I["rsi2"].shift(1) >= 10) & up200
    elif e == "rsi14_30":
        x = (I["rsi14"] < 30) & (I["rsi14"].shift(1) >= 30) & up200
    elif e == "rsi14_x50":
        x = cross_up(I["rsi14"], 50 + 0 * I["rsi14"]) & up200
    elif e == "brk20":
        x = cross_up(C, s[20]) & up200
    else:
        raise KeyError(e)
    return x.fillna(False).astype(bool)


def exit_static(I, x):
    """Exit conditions that do not depend on the position (None for position-dependent ones)."""
    C, s = I["C"], I["sma"]
    if x == "sma5":
        return C > s[5]
    if x == "rsi2_70":
        return I["rsi2"] > 70
    if x == "below50":
        return C < s[50]
    return None


# ------------------------------------------------------------------ simulator
def simulate(f, I, cand, prio, xname, cash, slots, w, start=None, end=None):
    """Gross daily returns (uninvested weight earns cash) and number of traded sides per day."""
    O, C = f["Open"].to_numpy(float), f["Close"].to_numpy(float)
    idx = f["Close"].index
    cols = list(f["Close"].columns)
    cand = cand.to_numpy(bool)
    prio = prio.to_numpy(float)
    xs = exit_static(I, xname)
    xs = xs.to_numpy(bool) if xs is not None else None
    atr = I["atr"].to_numpy(float)
    cr = cash.reindex(idx).ffill().fillna(0.0).to_numpy()
    i0 = 1 if start is None else max(1, idx.searchsorted(pd.Timestamp(start)))
    i1 = len(idx) if end is None else idx.searchsorted(pd.Timestamp(end), side="right")
    pos, rets, sides, expo, trades = {}, [], [], [], []
    for i in range(i0, len(idx)):
        r, ns = 0.0, 0
        for j in [j for j, p in pos.items() if p["exit"]]:
            p = pos.pop(j)
            px = O[i, j] if np.isfinite(O[i, j]) else p["last"]
            r += w * (px / p["last"] - 1)
            ns += 1
            trades.append((idx[p["ei"]], idx[i], cols[j], px / p["epx"] - 1, p["held"]))
        if i < i1:
            free = slots - len(pos)
            if free > 0:
                k = np.where(cand[i - 1])[0]
                if len(k):
                    pr = np.where(np.isfinite(prio[i - 1, k]), prio[i - 1, k], np.inf)
                    for j in [j for j in k[np.argsort(pr, kind="stable")] if j not in pos][:free]:
                        if np.isfinite(O[i, j]) and O[i, j] > 0:
                            pos[j] = {"ei": i, "epx": O[i, j], "last": O[i, j], "held": 0, "exit": False,
                                      "hi": O[i, j]}
                            ns += 1
        r += (1 - len(pos) * w) * cr[i] if len(pos) * w < 1 else 0.0
        for j, p in list(pos.items()):
            px = C[i, j]
            if not np.isfinite(px):
                pos.pop(j)
                ns += 1
                trades.append((idx[p["ei"]], idx[i], cols[j], p["last"] / p["epx"] - 1, p["held"]))
                continue
            r += w * (px / p["last"] - 1)
            p["last"], p["held"], p["hi"] = px, p["held"] + 1, max(p["hi"], px)
            if xname == "hold5":
                ex = p["held"] >= 5
            elif xname == "hold20":
                ex = p["held"] >= 20
            elif xname == "trail":
                ex = np.isfinite(atr[i, j]) and px < p["hi"] - 3 * atr[i, j]
            elif xname == "tp_sl":
                ex = px >= 1.10 * p["epx"] or px <= 0.95 * p["epx"]
            else:
                ex = bool(xs[i, j])
            p["exit"] = bool(ex) or p["held"] >= MAXHOLD
        rets.append(r)
        sides.append(ns)
        expo.append(len(pos) * w)
        if i >= i1 and not pos:
            break
    sl = idx[i0:i0 + len(rets)]
    return (pd.DataFrame({"gross": rets, "sides": sides, "expo": expo}, index=sl),
            pd.DataFrame(trades, columns=["entry", "exit", "ticker", "gross", "held"]))


# ------------------------------------------------------------------ statistics
def sharpe(x):
    x = np.asarray(x, float)
    return float(x.mean() / x.std() * math.sqrt(252)) if len(x) > 20 and x.std() > 0 else float("nan")


def stationary_idx(T, mean_block, rng):
    p = 1.0 / mean_block
    idx = np.empty(T, int)
    idx[0] = rng.integers(T)
    new = rng.random(T) < p
    starts = rng.integers(T, size=T)
    for t in range(1, T):
        idx[t] = starts[t] if new[t] else (idx[t - 1] + 1) % T
    return idx


def reality_check(D: np.ndarray, draws=1000, mean_block=20, seed=5):
    """White RC p-value for H0: max_k E[d_k] <= 0. D is T x K."""
    T = D.shape[0]
    m = D.mean(0)
    stat = math.sqrt(T) * m.max()
    rng = np.random.default_rng(seed)
    c = D - m
    hits = 0
    for _ in range(draws):
        ix = stationary_idx(T, mean_block, rng)
        hits += math.sqrt(T) * c[ix].mean(0).max() >= stat
    return float((hits + 1) / (draws + 1))


def boot_mean_p(d, draws=2000, mean_block=20, seed=7):
    d = np.asarray(d, float)
    T = len(d)
    rng = np.random.default_rng(seed)
    c = d - d.mean()
    hits = sum(c[stationary_idx(T, mean_block, rng)].mean() >= d.mean() for _ in range(draws))
    return float((hits + 1) / (draws + 1))


def evaluate(results, bench_ex, cash, spec):
    """results: {(e,x): (daily, trades)}. bench_ex: SPY daily excess returns."""
    main = spec["main"]
    out = {"combos": {}}
    dev_s, dev_e = spec["dev"]
    hold_s, hold_e = spec["hold"]

    def net_ex(daily, c, w_side):
        net = daily["gross"] - daily["sides"] * w_side * c / 1e4
        return net - cash.reindex(daily.index).ffill().fillna(0.0)

    w_side = spec["w"]
    series = {}
    for key, (daily, tr) in results.items():
        row = {}
        for pname, (s, e) in (("dev", spec["dev"]), ("hold", spec["hold"])):
            for c in spec["costs"]:
                ex = net_ex(daily, c, w_side).loc[s:e]
                row[f"{pname}_sharpe_{c}bp"] = round(sharpe(ex), 3)
            sub = daily.loc[s:e]
            t = tr[(tr["entry"] >= pd.Timestamp(s)) & (tr["entry"] <= pd.Timestamp(e or "2100-01-01"))]
            row[f"{pname}_trades"] = int(len(t))
            row[f"{pname}_win"] = round(float((t["gross"] > 0).mean()), 3) if len(t) else None
            row[f"{pname}_mean_trade"] = round(float(t["gross"].mean()), 4) if len(t) else None
            row[f"{pname}_exposure"] = round(float(sub["expo"].mean()), 3)
        out["combos"][f"{key[0]}|{key[1]}"] = row
        series[key] = net_ex(daily, main, w_side)
    keys = list(results)
    b_dev = bench_ex.loc[dev_s:dev_e]
    sd_b = b_dev.std()
    D, scale = [], {}
    for k in keys:
        x = series[k].loc[dev_s:dev_e].reindex(b_dev.index).fillna(0.0)
        scale[k] = sd_b / x.std() if x.std() > 0 else 0.0
        D.append((x * scale[k] - b_dev).to_numpy())
    D = np.column_stack(D)
    rc_p = reality_check(D)
    best = max(keys, key=lambda k: out["combos"][f"{k[0]}|{k[1]}"][f"dev_sharpe_{main}bp"])
    b_hold = bench_ex.loc[hold_s:hold_e]
    xh = series[best].loc[hold_s:hold_e].reindex(b_hold.index).fillna(0.0)
    dh = (xh * scale[best] - b_hold).to_numpy()
    hold_p = boot_mean_p(dh)
    tab = pd.DataFrame(out["combos"]).T
    tab["entry"] = [k.split("|")[0] for k in tab.index]
    tab["exit"] = [k.split("|")[1] for k in tab.index]
    col_d, col_h = f"dev_sharpe_{main}bp", f"hold_sharpe_{main}bp"
    tab[[col_d, col_h]] = tab[[col_d, col_h]].astype(float)
    out["by_exit"] = {x: {"dev": round(float(g[col_d].mean()), 3), "hold": round(float(g[col_h].mean()), 3)}
                      for x, g in tab.groupby("exit")}
    out["by_entry"] = {e: {"dev": round(float(g[col_d].mean()), 3), "hold": round(float(g[col_h].mean()), 3)}
                       for e, g in tab.groupby("entry")}
    out["rank_corr_dev_hold"] = round(float(tab[col_d].rank().corr(tab[col_h].rank())), 3)
    out["benchmark_sharpe"] = {"dev": round(sharpe(b_dev), 3), "hold": round(sharpe(b_hold), 3)}
    out["decision"] = {"rc_p_dev": rc_p, "best_dev": f"{best[0]}|{best[1]}",
                       "best_hold_mean_diff_annual": round(float(dh.mean() * 252), 4), "best_hold_p": hold_p,
                       "pass": bool(rc_p < 0.10 and dh.mean() > 0 and hold_p < 0.10)}
    return out


# ------------------------------------------------------------------ markets
def run_market(f, cash, prio, slots, w, spec, start=None, end=None):
    I = indicators(f)
    results = {}
    for e in ENTRIES:
        cand = entry_signal(I, e)
        if "eligible" in f:
            cand = cand & f["eligible"]
        for x in EXITS:
            results[(e, x)] = simulate(f, I, cand, prio, x, cash, slots, w, start, end)
    return results


def load_spy():
    import yfinance as yf
    df = yf.download(["SPY", "^IRX"], start="1993-01-01", auto_adjust=True, progress=False, threads=False)
    f = {k: df[k][["SPY"]].dropna() for k in ("Open", "High", "Low", "Close")}
    idx = f["Close"].index
    f = {k: v.reindex(idx) for k, v in f.items()}
    cash = (df["Close"]["^IRX"].reindex(idx).ffill() / 100 / 252).shift(1).fillna(0.0)
    return f, cash


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--market", choices=["A_spy", "B_stocks"], required=True)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    if a.market == "A_spy":
        f, cash = load_spy()
        spec = {**MARKETS["A_spy"], "w": 1.0}
        prio = pd.DataFrame(0.0, index=f["Close"].index, columns=["SPY"])
        res = run_market(f, cash, prio, 1, 1.0, spec)
        bench = f["Close"]["SPY"].pct_change() - cash
    else:
        import hv
        import ma
        f, member, spy, meta = hv.load_market(start="2016-06-01")
        _, cash_all = load_spy()
        cash = cash_all.reindex(f["Close"].index).ffill().fillna(0.0)
        f["eligible"] = ma.base_mask(f, member)
        prio = -(f["Close"] * f["Volume"]).rolling(20, min_periods=20).median()
        spec = {**MARKETS["B_stocks"], "w": 0.10}
        res = run_market(f, cash, prio, 10, 0.10, spec, start="2018-01-01", end="2026-08-31")
        bench = spy.pct_change().reindex(f["Close"].index) - cash
    rep = {"market": a.market, **evaluate(res, bench.dropna(), cash, spec)}
    text = json.dumps(rep, indent=1, default=str)
    print("KALMAN_RULES_BEGIN"); print(text); print("KALMAN_RULES_END")
    if a.out:
        open(a.out, "w").write(text)


if __name__ == "__main__":
    main()
