"""KALMAN-TARGET: volatility-targeted leverage on the frozen candidate. See PROTOCOL.md. Research only."""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
for sub in ("kalman_robust", "kalman_zoo", "kalman_trend_v1"):
    sys.path.insert(0, os.path.join(HERE, "..", sub))

TARGETS = (0.10, 0.125, 0.15, 0.175, 0.20, 0.25)
LMAX, SPREAD, RELEV_BP = 3.0, 0.005, 10
DEV = ("2010-01-01", None)
HOLD = ("2003-07-01", "2009-12-31")


def leverage_path(r: pd.Series, target: float) -> pd.Series:
    """Leverage for each day, decided at the previous month-end from data up to that month-end."""
    vol = r.rolling(63, min_periods=63).std() * math.sqrt(252)
    me = r.groupby(r.index.to_period("M")).apply(lambda s: s.index[-1])
    lev = pd.Series(np.nan, index=r.index)
    for d in me:
        v = vol.loc[d]
        if np.isfinite(v) and v > 0:
            lev.loc[d] = min(LMAX, target / v)
    return lev.shift(1).ffill()        # effective from the session after the month-end


def levered(r: pd.Series, cash: pd.Series, lev: pd.Series) -> pd.Series:
    cash = cash.reindex(r.index).fillna(0.0)
    L = lev.reindex(r.index)
    fin = np.maximum(L - 1, 0) * (cash + SPREAD / 252)
    change = L.diff().abs().fillna(0.0) * RELEV_BP / 1e4
    return (L * r - fin - change).where(L.notna())


def stats(x: pd.Series, per, lev=None):
    s, e = per
    x = x.loc[s:e].dropna()
    if len(x) < 60:
        return {}
    eq = (1 + x).cumprod()
    yrs = len(x) / 252
    m = (1 + x).groupby(x.index.to_period("M")).prod() - 1
    y = (1 + x).groupby(x.index.year).prod() - 1
    full_years = [k for k in y.index if (x.index.year == k).sum() > 200]
    out = {"cagr": round(float(eq.iloc[-1] ** (1 / yrs) - 1), 4), "vol": round(float(x.std() * math.sqrt(252)), 4),
           "sharpe": round(float(x.mean() / x.std() * math.sqrt(252)), 3),
           "max_dd": round(float((eq / eq.cummax() - 1).min()), 4),
           "worst_month": round(float(m.min()), 4), "losing_months": round(float((m < 0).mean()), 3),
           "years_ge_20pct": round(float((y.loc[full_years] >= 0.20).mean()), 3) if full_years else None,
           "calendar": {int(k): round(float(v), 4) for k, v in y.items() if k in (2008, 2020, 2022)}}
    if lev is not None:
        out["avg_leverage"] = round(float(lev.loc[s:e].mean()), 2)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    import robust as RB
    import zoo as Z
    prices, aux, cash = Z.load()
    d = RB.run(prices, aux, cash, RB.BASE, start="2002-06-01")
    r = d["ret"]
    rep = {"data_last": str(prices.index[-1].date()), "candidate_start": str(r.index[0].date()), "targets": {}}
    for t in TARGETS:
        lev = leverage_path(r, t)
        x = levered(r, cash, lev)
        rep["targets"][f"{t:.3f}"] = {p: stats(x, per, lev) for p, per in (("dev", DEV), ("hold", HOLD))}
    spy = prices["SPY"].pct_change()
    qqq = prices["QQQ"].pct_change()
    spy2 = 2 * spy - (cash + SPREAD / 252)
    rep["comparisons"] = {n: {p: stats(s, per) for p, per in (("dev", DEV), ("hold", HOLD))}
                          for n, s in (("SPY", spy), ("QQQ", qqq), ("SPY_2x_daily", spy2))}
    ok = [t for t in TARGETS if rep["targets"][f"{t:.3f}"]["dev"].get("cagr", 0) >= 0.20]
    pick = min(ok) if ok else max(TARGETS, key=lambda t: rep["targets"][f"{t:.3f}"]["dev"].get("cagr", 0))
    h = rep["targets"][f"{pick:.3f}"]["hold"]
    sh = rep["comparisons"]["SPY"]["hold"]
    rep["decision"] = {"target_selected": pick, "dev_reaches_20pct": bool(ok),
                       "hold_cagr_ge_10pct": h["cagr"] >= 0.10,
                       "hold_dd_better_than_spy": h["max_dd"] > sh["max_dd"],
                       "hold_2008_better_than_spy": h["calendar"].get(2008, -1) > sh["calendar"].get(2008, -1)}
    rep["decision"]["pass"] = bool(ok) and all(rep["decision"][k] for k in
                                               ("hold_cagr_ge_10pct", "hold_dd_better_than_spy", "hold_2008_better_than_spy"))
    text = json.dumps(rep, indent=1, default=str)
    print("KALMAN_TARGET_BEGIN"); print(text); print("KALMAN_TARGET_END")
    if a.out:
        open(a.out, "w").write(text)


if __name__ == "__main__":
    main()
