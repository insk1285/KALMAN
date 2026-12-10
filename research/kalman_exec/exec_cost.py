"""KALMAN-EXEC: how costly is it to get leverage via leveraged ETFs? Research only, no orders.

For each leveraged ETF we compare its daily total return with the 'ideal' financed k-times
underlying: k * r_und - (k - 1) * T-bill. The gap (annualized mean) is the all-in cost of the
ETF route vs borrowing at the T-bill rate (fees, swap spreads, trading). Margin and futures routes
are summarized in RESULTS.md from published broker rates and literature, not measured here.
"""
from __future__ import annotations

import argparse
import json
import math

import numpy as np
import pandas as pd

PAIRS = [("SSO", "SPY", 2), ("UPRO", "SPY", 3), ("QLD", "QQQ", 2), ("TQQQ", "QQQ", 3),
         ("UBT", "TLT", 2), ("TMF", "TLT", 3), ("UST", "IEF", 2), ("UGL", "GLD", 2)]
WINDOWS = {"full": None, "last5y": 5, "last2y": 2}


def gap_stats(etf: pd.Series, und: pd.Series, cash: pd.Series, k: int) -> dict:
    df = pd.concat([etf.pct_change(), und.pct_change(), cash], axis=1, keys=["e", "u", "c"]).dropna()
    ideal = k * df["u"] - (k - 1) * df["c"]
    g = df["e"] - ideal
    g = g[g.abs() < 0.05]                         # drop obvious vendor glitches (split days)
    eq_e, eq_i = (1 + df["e"]).prod(), (1 + ideal).prod()
    yrs = len(df) / 252
    return {"start": str(df.index[0].date()), "n": int(len(df)),
            "ann_gap_mean": round(float(g.mean() * 252), 4),
            "ann_tracking_error": round(float(g.std() * math.sqrt(252)), 4),
            "cagr_etf": round(float(eq_e ** (1 / yrs) - 1), 4),
            "cagr_ideal": round(float(eq_i ** (1 / yrs) - 1), 4)}


def run(px: pd.DataFrame, cash: pd.Series) -> dict:
    out = {}
    for e, u, k in PAIRS:
        if e not in px or u not in px or px[e].notna().sum() < 300:
            out[e] = {"error": "no data"}
            continue
        res = {}
        for w, yrs in WINDOWS.items():
            sl = px if yrs is None else px.loc[px.index[-1] - pd.DateOffset(years=yrs):]
            res[w] = gap_stats(sl[e].dropna(), sl[u].dropna(), cash, k)
        out[e] = {"underlying": u, "k": k, **res}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    import yfinance as yf
    want = sorted({x for p in PAIRS for x in p[:2]} | {"^IRX"})
    df = yf.download(want, start="2006-01-01", auto_adjust=True, progress=False, threads=False)["Close"]
    df = df.sort_index()
    cash = (df["^IRX"].ffill() / 100 / 252).shift(1)
    px = df.drop(columns="^IRX")
    rep = {"data_last": str(px.index[-1].date()), "pairs": run(px, cash)}
    text = json.dumps(rep, indent=1)
    print("KALMAN_EXEC_BEGIN"); print(text); print("KALMAN_EXEC_END")
    if a.out:
        open(a.out, "w").write(text)


if __name__ == "__main__":
    main()
