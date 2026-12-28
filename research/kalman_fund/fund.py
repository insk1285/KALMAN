"""KALMAN-FUND: growth / corporate-earnings / rate regimes, point-in-time. See PROTOCOL.md. Research only."""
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
for sub in ("kalman_robust", "kalman_zoo", "kalman_trend_v1", "kalman_v4data", "kalman_v4", "kalman_target"):
    sys.path.insert(0, os.path.join(HERE, "..", sub))
import robust as RB  # noqa: E402
import zoo as Z  # noqa: E402
import target as TG  # noqa: E402
from strategy import backtest, metrics  # noqa: E402

FLAGS = ("G", "E", "R")
G_MIN, R_MAX_RISE, R_WIN = 0.01, 0.50, 126
DEV = ("2010-01-01", None)
D1019 = ("2010-01-01", "2019-12-31")
D2026 = ("2020-01-01", None)
HOLD = ("2003-07-01", "2009-12-31")


# ------------------------------------------------------------------ point-in-time readers
def snapshot(v: pd.DataFrame, d: pd.Timestamp) -> pd.Series:
    """The whole series as it was published at d (one vintage)."""
    cur = v[(v["realtime_start"] <= d) & (v["realtime_end"] >= d)].dropna(subset=["value"])
    return cur.set_index("date")["value"].sort_index()


def yoy_at(v: pd.DataFrame, d: pd.Timestamp, lag: int = 0):
    """YoY growth of the latest quarter (minus `lag` quarters) inside the vintage at d."""
    s = snapshot(v, d)
    if len(s) < 5 + lag:
        return None, None
    q = s.index[-1 - lag]
    prev = q - pd.DateOffset(years=1)
    if prev not in s.index or s[prev] <= 0:
        return None, None
    return float(s[q] / s[prev] - 1), q


def rate_change_at(dgs10: tuple[pd.Series, pd.Series], d: pd.Timestamp):
    val, pub = dgs10
    x = val[pub <= d]
    if len(x) < R_WIN + 1:
        return None
    return float(x.iloc[-1] - x.iloc[-1 - R_WIN])


def flags_at(gdp, cp, dgs10, d) -> dict:
    g, gq = yoy_at(gdp, d)
    e, eq = yoy_at(cp, d)
    r = rate_change_at(dgs10, d)
    g1, _ = yoy_at(gdp, d, 1)
    e1, _ = yoy_at(cp, d, 1)
    return {"G": None if g is None else g > G_MIN, "E": None if e is None else e > 0,
            "R": None if r is None else r < R_MAX_RISE,
            "G_dir": None if g is None or g1 is None else g >= g1,
            "E_dir": None if e is None or e1 is None else e >= e1,
            "gdp_yoy": g, "gdp_q": None if gq is None else str(gq.date()),
            "cp_yoy": e, "cp_q": None if eq is None else str(eq.date()), "dgs10_chg": r}


def flag_table(gdp, cp, dgs10, dates) -> pd.DataFrame:
    return pd.DataFrame({d: flags_at(gdp, cp, dgs10, d) for d in dates}).T


def n_on(row) -> tuple[int, int]:
    v = [bool(row[k]) for k in FLAGS if row[k] is not None and not (isinstance(row[k], float) and math.isnan(row[k]))]
    return sum(v), len(v)


def fund_vote(prices, table: pd.DataFrame) -> pd.DataFrame:
    rows = {}
    for d, r in table.iterrows():
        on, n = n_on(r)
        s = on / n if n else 1.0
        rows[d] = pd.Series({"SPY": s, "IEF": 1 - s})
    return pd.DataFrame(rows).T


def release_lag(v: pd.DataFrame) -> dict:
    first = v.dropna(subset=["value"]).groupby("date")["realtime_start"].min()
    qe = first.index + pd.offsets.QuarterEnd(0)
    lag = (first - qe).dt.days
    lag = lag[first > first.min()]            # drop obs that pre-date ALFRED tracking
    return {"median_days_after_quarter_end": float(lag.median()), "min": int(lag.min()), "n": int(len(lag))}


# ------------------------------------------------------------------ strategies
def decisions(prices, aux, table, dates):
    comps = RB.components(prices, aux, RB.BASE, dates)
    fv = fund_vote(prices, table.reindex(dates))
    out = {"candidate": RB.blend(prices, comps, RB.BASE["wts"]),
           "fund_vote": fv.reindex(columns=prices.columns).fillna(0.0),
           "cand_fund": RB.blend(prices, {"trend": comps["trend"], "macro": fv, "rp": comps["rp"]}, RB.BASE["wts"]),
           "cand_fund4": RB.blend(prices, {"trend": comps["trend"], "macro": comps["macro"], "fund": fv,
                                           "rp": comps["rp"]}, (.25, .25, .25, .25))}
    return out


def overlay_leverage(lev: pd.Series, table: pd.DataFrame) -> pd.Series:
    """Cap leverage at 1 in months whose decision had <= 1 flag on. Same timing as TG.leverage_path."""
    cap = pd.Series(np.nan, index=lev.index)
    for d, r in table.iterrows():
        on, n = n_on(r)
        if d in cap.index:
            cap.loc[d] = 1.0 if (n and on <= 1) else np.inf
    cap = cap.shift(1).ffill().fillna(np.inf)
    return np.minimum(lev, cap)


def run_all(prices, aux, cash, table):
    dates = RB.decision_dates(prices.index, 0)
    dec = decisions(prices, aux, table, dates)
    start = pd.Timestamp("2002-06-01") - pd.Timedelta(days=40)
    daily = {k: backtest(prices, v.loc[start:], RB.BASE["cost"], cash)["ret"] for k, v in dec.items()}
    daily["SPY"] = backtest(prices, Z.static(prices, {"SPY": 1}).loc[start:], 10, cash)["ret"]
    lev_c = TG.leverage_path(daily["candidate"], 0.20)
    daily["lev_candidate"] = TG.levered(daily["candidate"], cash, lev_c)
    lev_o = overlay_leverage(lev_c, table)
    daily["lev_cand_overlay"] = TG.levered(daily["candidate"], cash, lev_o)
    lev_f = TG.leverage_path(daily["cand_fund"], 0.20)
    daily["lev_cand_fund"] = TG.levered(daily["cand_fund"], cash, lev_f)
    levs = {"lev_candidate": lev_c, "lev_cand_overlay": lev_o, "lev_cand_fund": lev_f}
    return daily, levs


def perf(r: pd.Series, per, lev=None) -> dict:
    x = r.loc[per[0]:per[1]].dropna()
    out = TG.stats(x, (None, None), None if lev is None else lev.loc[per[0]:per[1]])
    return out


def regime_diag(prices, table: pd.DataFrame) -> dict:
    lp = np.log(prices[["SPY", "IEF"]])
    spy_d = prices["SPY"].pct_change()
    dates = list(table.index)
    rows = []
    for i, d in enumerate(dates[:-1]):
        a, b = lp.index.get_loc(d) + 1, lp.index.get_loc(dates[i + 1]) + 1
        if b >= len(lp):
            continue
        seg = lp.iloc[b] - lp.iloc[a]
        r = table.loc[d]
        on, n = n_on(r)
        rows.append({"d": d, "spy": seg["SPY"], "spy_ief": seg["SPY"] - seg["IEF"],
                     "vol": float(spy_d.iloc[a + 1:b + 1].std() * math.sqrt(252)),
                     "n_on": on if n == 3 else None,
                     **{k: r[k] for k in FLAGS + ("G_dir", "E_dir")}})
    df = pd.DataFrame(rows).set_index("d")
    df = df.loc["2003-01-01":]

    def summ(m):
        x = df[m]
        return {"months": int(len(x)), "spy_mean": round(float(x["spy"].mean()), 4),
                "spy_minus_ief": round(float(x["spy_ief"].mean()), 4),
                "fwd_vol": round(float(x["vol"].mean()), 3), "worst": round(float(x["spy"].min()), 4) if len(x) else None}
    out = {"by_flag": {}, "by_count": {}, "cells": {}}
    for k in FLAGS + ("G_dir", "E_dir"):
        ok = df[k].notna()
        on, off = ok & (df[k] == True), ok & (df[k] == False)  # noqa: E712
        a, b = df.loc[on, "spy_ief"], df.loc[off, "spy_ief"]
        t = (a.mean() - b.mean()) / math.sqrt(a.var() / len(a) + b.var() / len(b)) if len(a) > 2 and len(b) > 2 else None
        out["by_flag"][k] = {"on": summ(on), "off": summ(off), "welch_t_spy_minus_ief": None if t is None else round(float(t), 2)}
    for c in range(4):
        m = df["n_on"] == c
        if m.any():
            out["by_count"][str(c)] = summ(m)
    full = df.dropna(subset=list(FLAGS))
    for key, g in full.groupby([full[k].astype(bool) for k in FLAGS]):
        out["cells"]["".join(f"{f}{'+' if v else '-'}" for f, v in zip(FLAGS, key))] = summ(df.index.isin(g.index))
    return out


def evaluate(daily, levs, cash):
    rep = {}
    for k, r in daily.items():
        rep[k] = {p: perf(r, per, levs.get(k)) for p, per in
                  (("dev", DEV), ("2010_19", D1019), ("2020_26", D2026), ("hold", HOLD))}
    import v4 as V4
    M = pd.DataFrame({k: Z.monthly(pd.DataFrame({"ret": r}).dropna().loc[DEV[0]:]) for k, r in daily.items()}).dropna().iloc[1:-1]
    sh = lambda k, p: rep[k][p].get("sharpe", -9)  # noqa: E731
    dec = {}
    for ch in ("cand_fund", "cand_fund4"):
        p, md = V4.paired_bootstrap(M[ch] - M["candidate"])
        dec[ch] = {"paired_p": round(p, 4), "mean_monthly_diff": round(md, 5),
                   "better_2010_19": sh(ch, "2010_19") > sh("candidate", "2010_19"),
                   "better_2020_26": sh(ch, "2020_26") > sh("candidate", "2020_26"),
                   "better_hold": sh(ch, "hold") > sh("candidate", "hold")}
        dec[ch]["pass"] = bool(all(dec[ch][x] for x in ("better_2010_19", "better_2020_26", "better_hold")) and p < 0.10)
    o, b = rep["lev_cand_overlay"], rep["lev_candidate"]
    dec["lev_cand_overlay"] = {"dd_better_dev": o["dev"]["max_dd"] > b["dev"]["max_dd"],
                               "dd_better_hold": o["hold"]["max_dd"] > b["hold"]["max_dd"],
                               "hold_cagr_not_lower": o["hold"]["cagr"] >= b["hold"]["cagr"],
                               "dev_cagr_within_1pp": o["dev"]["cagr"] >= b["dev"]["cagr"] - 0.01}
    dec["lev_cand_overlay"]["pass"] = all(dec["lev_cand_overlay"].values())
    p5, md5 = V4.paired_bootstrap(M["lev_cand_fund"] - M["lev_candidate"])
    dec["lev_cand_fund"] = {"paired_p": round(p5, 4), "mean_monthly_diff": round(md5, 5),
                            "meaningful": dec["cand_fund"]["pass"]}
    S = ["fund_vote", "cand_fund", "cand_fund4", "lev_cand_overlay", "lev_cand_fund"]
    sc = M.mul(M["SPY"].std() / M.std(), axis=1)
    p_rc, t_rc = Z.reality_check(sc[S].sub(sc["SPY"], axis=0))
    return rep, dec, {"p": round(p_rc, 4), "max_t": round(t_rc, 2), "months": int(len(M))}


# ------------------------------------------------------------------ main
def load_fred(key):
    import requests
    import v4data as D
    s = requests.Session()
    gdp, h1 = D.fred_vintages("GDPC1", key, s)
    cp, h2 = D.fred_vintages("CP", key, s)
    r, h3 = D.fred_vintages("DGS10", key, s)
    fr = D.first_release(r, 1).dropna(subset=["first_value"]).sort_index()
    audit = {"GDPC1": {"sha256": h1, "rows": int(len(gdp)), "vintages": int(gdp["realtime_start"].nunique()),
                       "first_vintage": str(gdp["realtime_start"].min().date()), "release_lag": release_lag(gdp)},
             "CP": {"sha256": h2, "rows": int(len(cp)), "vintages": int(cp["realtime_start"].nunique()),
                    "first_vintage": str(cp["realtime_start"].min().date()), "release_lag": release_lag(cp)},
             "DGS10": {"sha256": h3, "obs": int(len(fr)), "assumed_lag_obs": int(fr["assumed_lag"].sum())}}
    return gdp, cp, (fr["first_value"], fr["first_public"]), audit


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    key = (os.environ.get("FRED_API_KEY") or "").strip()
    if not key:
        raise SystemExit("fail-closed: FRED_API_KEY not available")
    prices, aux, cash = Z.load()
    gdp, cp, dgs10, audit = load_fred(key)
    dates = RB.decision_dates(prices.index, 0)
    table = flag_table(gdp, cp, dgs10, dates)
    daily, levs = run_all(prices, aux, cash, table)
    rep, dec, rc = evaluate(daily, levs, cash)
    last = table.iloc[-1].to_dict()
    share = {k: round(float(table[k].dropna().astype(bool).mean()), 3) for k in FLAGS}
    out = {"data": {"prices_last": str(prices.index[-1].date()),
                    "prices_sha256": hashlib.sha256(prices.round(6).to_csv().encode()).hexdigest(), "fred": audit},
           "flag_share_on": share, "flags_last": last, "decision": dec, "reality_check_vol_matched": rc,
           "performance": rep, "regime_diagnostics": regime_diag(prices, table),
           "flags_recent": {str(d.date()): {k: table.at[d, k] for k in FLAGS + ("gdp_yoy", "cp_yoy", "dgs10_chg")}
                            for d in table.index[-6:]}}
    text = json.dumps(out, indent=1, default=str)
    print("KALMAN_FUND_BEGIN"); print(text); print("KALMAN_FUND_END")
    if a.out:
        open(a.out, "w").write(text)


if __name__ == "__main__":
    main()
