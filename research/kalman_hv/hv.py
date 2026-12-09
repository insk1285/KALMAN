"""KALMAN-HV: short-term rules on high-volatility S&P 500 stocks. See PROTOCOL.md.

Research only. Signals decided at close t use data up to t; fills happen on t+1 or later.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "kalman_universe"))

DEV = ("2018-01-02", "2022-12-31")
HOLD = ("2023-01-01", "2026-08-31")
SLOTS, W = 10, 0.10
COSTS = (10, 25)
STRATS = ("S1_rsi2", "S2_ibs", "S3_breakout")
MAX_HOLD = {"S1_rsi2": 10, "S2_ibs": 5}


# ------------------------------------------------------------------ data
def load_market(start="2016-06-01"):
    import universe as u
    import yfinance as yf
    raw = u.fetch(u.HIST_URL)
    mem = u.load_membership(raw)
    suspects = set(u.reuse_suspects(mem))
    ever = sorted(set().union(*mem.loc["2016-01-01":]))
    df = yf.download([u.yahoo_symbol(t) for t in ever] + ["SPY"], start=start, auto_adjust=True,
                     progress=False, threads=True, group_by="column")
    fields = {k: df[k].sort_index() for k in ("Open", "High", "Low", "Close", "Volume")}
    for k in fields:
        fields[k].columns = [c.replace("-", ".") for c in fields[k].columns]
    spy = fields["Close"]["SPY"].dropna()
    idx = spy.index
    fields = {k: v.reindex(idx).drop(columns=["SPY"], errors="ignore") for k, v in fields.items()}
    first_member = {}
    for d, m in mem.loc["2016-01-01":].items():
        for t in m:
            first_member.setdefault(t, d)
    C = fields["Close"]
    late = {t for t in C.columns if C[t].first_valid_index() is not None and
            C[t].first_valid_index() > max(first_member.get(t, idx[0]), idx[0]) + pd.Timedelta(days=40)}
    keep = [c for c in C.columns if c not in suspects | late and C[c].notna().any()]
    fields = {k: v[keep] for k, v in fields.items()}
    pos = mem.index.searchsorted(idx, side="right") - 1
    member = pd.DataFrame([[c in mem.iloc[p] for c in keep] if p >= 0 else [False] * len(keep) for p in pos],
                          index=idx, columns=keep)
    meta = {"membership_sha256": hashlib.sha256(raw).hexdigest(), "tickers": len(keep),
            "excluded": len(suspects | late), "first": str(idx[0].date()), "last": str(idx[-1].date())}
    return fields, member, spy, meta


# ------------------------------------------------------------------ features
def rsi(C, n=2):
    d = C.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = up / dn.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(dn > 0, 100.0)


def features(f, member):
    O, H, L, C, V = (f[k] for k in ("Open", "High", "Low", "Close", "Volume"))
    lr = np.log(C).diff()
    vol63 = lr.rolling(63, min_periods=63).std() * math.sqrt(252)
    dv20 = (C * V).rolling(20, min_periods=20).median()
    hist = C.notna().cumsum()
    base = member & (hist >= 252) & (C >= 5) & (dv20 >= 20e6) & vol63.notna()
    pct = vol63.where(base).rank(axis=1, pct=True)
    hv = base & (pct >= 0.8)
    sma200 = C.rolling(200, min_periods=200).mean()
    rng = H - L
    F = {"hv": hv, "trend": C > sma200, "vol63": vol63, "rsi2": rsi(C, 2),
         "ibs": ((C - L) / rng).where(rng > 0), "down": C < C.shift(1),
         "sma5": C.rolling(5, min_periods=5).mean(), "prev_high": H.shift(1), "range": rng}
    return F


def signals(F, strat):
    """Return (candidate mask at close t, priority score: lower = first)."""
    elig = F["hv"] & F["trend"]
    if strat == "S1_rsi2":
        return elig & (F["rsi2"] < 10), F["rsi2"]
    if strat == "S2_ibs":
        return elig & (F["ibs"] < 0.15) & F["down"], F["ibs"]
    if strat == "S3_breakout":
        return elig, -F["vol63"]
    raise KeyError(strat)


def exit_flag(F, strat):
    """Exit signal observed at close t (executed at the open of t+1)."""
    C = F["_C"]
    if strat == "S1_rsi2":
        return C > F["sma5"]
    if strat == "S2_ibs":
        return C > F["prev_high"]
    return None


# ------------------------------------------------------------------ simulation
def simulate(f, F, strat, cost_bp, start, end):
    O, H, C = (f[k].to_numpy(float) for k in ("Open", "High", "Close"))
    idx = f["Close"].index
    cols = list(f["Close"].columns)
    cand, score = signals(F, strat)
    cand, score = cand.to_numpy(bool), score.to_numpy(float)
    xf = exit_flag(F, strat)
    xf = xf.to_numpy(bool) if xf is not None else None
    rngv = F["range"].to_numpy(float)
    i0 = idx.searchsorted(pd.Timestamp(start))
    i1 = idx.searchsorted(pd.Timestamp(end), side="right")    # no new entries at or after i1
    c = cost_bp / 1e4
    pos = {}                                   # j -> dict(entry_i, entry_px, last_px, held, exit_next)
    rets, expo, trades = [], [], []
    for i in range(i0, len(idx)):
        r = 0.0
        # 1. exits at today's open (decided at yesterday's close)
        for j in [j for j, p in pos.items() if p["exit_next"]]:
            p = pos.pop(j)
            px = O[i, j] if np.isfinite(O[i, j]) else p["last_px"]
            r += W * (px / p["last_px"] - 1) - W * c
            trades.append((idx[p["entry_i"]], idx[i], cols[j], px / p["entry_px"] - 1, p["held"]))
        # 2. entries today, from signals decided at yesterday's close
        if i - 1 >= 0 and i < i1:
            free = SLOTS - len(pos)
            if free > 0:
                k = np.where(cand[i - 1] & np.isfinite(score[i - 1]))[0]
                k = [j for j in k[np.argsort(score[i - 1, k], kind="stable")] if j not in pos]
                for j in k[:free]:
                    if not np.isfinite(O[i, j]):
                        continue
                    if strat == "S3_breakout":
                        trig = O[i, j] + 0.5 * rngv[i - 1, j]
                        if not (np.isfinite(trig) and np.isfinite(H[i, j]) and H[i, j] >= trig):
                            continue
                        epx = max(O[i, j], trig)
                    else:
                        epx = O[i, j]
                    pos[j] = {"entry_i": i, "entry_px": epx, "last_px": epx, "held": 0, "exit_next": False}
                    r -= W * c
        # 3. mark to close, decide exits for tomorrow's open
        for j, p in list(pos.items()):
            px = C[i, j]
            if not np.isfinite(px):                  # missing: close at last available price
                pos.pop(j)
                trades.append((idx[p["entry_i"]], idx[i], cols[j], p["last_px"] / p["entry_px"] - 1, p["held"]))
                r -= W * c
                continue
            r += W * (px / p["last_px"] - 1)
            p["last_px"], p["held"] = px, p["held"] + 1
            if strat == "S3_breakout":
                p["exit_next"] = True
            else:
                p["exit_next"] = bool(xf[i, j]) or p["held"] >= MAX_HOLD[strat]
        rets.append(r)
        expo.append(len(pos) * W)
        if i >= i1 and not pos:
            break
    daily = pd.DataFrame({"ret": rets, "expo": expo}, index=idx[i0:i0 + len(rets)])
    tr = pd.DataFrame(trades, columns=["entry", "exit", "ticker", "gross", "held"])
    return daily, tr


# ------------------------------------------------------------------ evaluation
def perf(r: pd.Series):
    if len(r) < 20 or r.std() == 0:
        return {}
    eq = (1 + r).cumprod()
    yrs = len(r) / 252
    return {"cagr": round(float(eq.iloc[-1] ** (1 / yrs) - 1), 4), "vol": round(float(r.std() * math.sqrt(252)), 4),
            "sharpe": round(float(r.mean() / r.std() * math.sqrt(252)), 3),
            "max_dd": round(float((eq / eq.cummax() - 1).min()), 4)}


def placebo_p(f, F, tr, strat, draws=1000, seed=11):
    """One-sided p: share of random-entry draws whose mean gross trade return >= actual."""
    if len(tr) < 20:
        return None, None
    O = f["Open"].to_numpy(float)
    idx = f["Close"].index
    pool = (F["hv"] & F["trend"]).to_numpy(bool)
    ei = idx.get_indexer(tr["entry"])
    xi = idx.get_indexer(tr["exit"])
    if strat == "S3_breakout":
        xi = np.minimum(ei + 1, len(idx) - 1)
    rng = np.random.default_rng(seed)
    acts, sums = [], np.zeros(draws)
    for e, x, g in zip(ei, xi, tr["gross"].to_numpy()):
        p = np.where(pool[e - 1] & np.isfinite(O[e]) & np.isfinite(O[x]))[0]
        if not len(p):
            continue
        rr = O[x, p] / O[e, p] - 1
        sums += rr[rng.integers(len(p), size=draws)]
        acts.append(g)
    if len(acts) < 20:
        return None, None
    means = sums / len(acts)
    actual = float(np.mean(acts))
    return round(float((np.sum(means >= actual) + 1) / (draws + 1)), 4), round(float(means.mean()), 5)


def trade_stats(tr):
    if not len(tr):
        return {"trades": 0}
    g = tr["gross"]
    return {"trades": int(len(tr)), "win_rate": round(float((g > 0).mean()), 3),
            "mean_gross": round(float(g.mean()), 5), "median_gross": round(float(g.median()), 5),
            "avg_hold": round(float(tr["held"].mean()), 2)}


def benchmarks(f, F, spy, per):
    s, e = per
    C = f["Close"]
    r = C.pct_change().where(F["hv"].shift(1).fillna(False).astype(bool))
    ew = r.mean(axis=1).fillna(0.0).loc[s:e]
    return {"spy": perf(spy.pct_change().loc[s:e].dropna()), "ew_hv_universe": perf(ew)}


def diagnostics(f, F):
    """Data sanity of the pool used by the placebo (read-only; does not change any rule)."""
    O, C = f["Open"], f["Close"]
    pool = (F["hv"] & F["trend"]).shift(1).fillna(False).astype(bool)
    oo = (O.shift(-1) / O - 1).where(pool)
    co = (O / C.shift(1) - 1).where(pool)
    oc = (C / O - 1).where(pool)
    out = {}
    for name, x in (("open_to_next_open", oo), ("prev_close_to_open", co), ("open_to_close", oc)):
        v = x.stack()
        v = v[np.isfinite(v)]
        out[name] = {"n": int(len(v)), "mean": round(float(v.mean()), 5), "median": round(float(v.median()), 5),
                     "p001": round(float(v.quantile(0.001)), 4), "p999": round(float(v.quantile(0.999)), 4),
                     "abs_gt_50pct": int((v.abs() > 0.5).sum()),
                     "mean_trimmed_1pct": round(float(v[(v > v.quantile(.01)) & (v < v.quantile(.99))].mean()), 5)}
    big = oo.stack()
    big = big[np.isfinite(big) & (big.abs() > 0.5)].sort_values(key=abs, ascending=False).head(15)
    out["largest_open_to_open"] = [[str(d.date()), t, round(float(v), 3)] for (d, t), v in big.items()]
    bad_ohlc = ((f["High"] < np.maximum(O, C))
                | (f["Low"] > np.minimum(O, C))).where(F["hv"]).stack()
    out["ohlc_inconsistent_hv_rows"] = int(bad_ohlc.sum())
    return out


def run_all(f, member, spy, draws=1000):
    F = features(f, member)
    F["_C"] = f["Close"]
    rep = {"strategies": {}, "benchmarks": {p: benchmarks(f, F, spy, per) for p, per in (("dev", DEV), ("hold", HOLD))},
           "hv_names_per_day": round(float(F["hv"].sum(axis=1).loc[DEV[0]:HOLD[1]].mean()), 1)}
    for s in STRATS:
        out = {}
        for pname, per in (("dev", DEV), ("hold", HOLD)):
            res = {}
            for cb in COSTS:
                daily, tr = simulate(f, F, s, cb, *per)
                res[f"{cb}bp"] = perf(daily["ret"])
                res["avg_exposure"] = round(float(daily["expo"].mean()), 3)
                if cb == COSTS[0]:
                    tr0 = tr
                    if pname == "dev":
                        y22 = daily["ret"].loc["2022"]
                        res["return_2022_10bp"] = round(float((1 + y22).prod() - 1), 4) if len(y22) else None
            res.update(trade_stats(tr0))
            p, pm = placebo_p(f, F, tr0, s, draws)
            res["placebo_p"], res["placebo_mean_gross"] = p, pm
            out[pname] = res
        ok = all(out[p]["25bp"].get("sharpe", -9) >= 0.5 and out[p]["placebo_p"] is not None
                 and out[p]["placebo_p"] < 0.10 / 3 for p in ("dev", "hold"))
        out["pass"] = bool(ok)
        rep["strategies"][s] = out
    rep["passing"] = [s for s in STRATS if rep["strategies"][s]["pass"]]
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    f, member, spy, meta = load_market()
    rep = {"data": meta, **run_all(f, member, spy)}
    F = features(f, member)
    rep["diagnostics"] = diagnostics(f, F)
    text = json.dumps(rep, indent=1, default=str)
    print("KALMAN_HV_BEGIN"); print(text); print("KALMAN_HV_END")
    if a.out:
        open(a.out, "w").write(text)


if __name__ == "__main__":
    main()
