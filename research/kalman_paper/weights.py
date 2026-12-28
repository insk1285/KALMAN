"""Monthly paper-weight table for the frozen candidate (KALMAN robust BASE). Research only.

Produces target weights for recent complete month-ends plus a preview at the latest close.
No orders, no broker, no live systems. Fails closed on stale or incomplete data.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
for sub in ("kalman_robust", "kalman_zoo", "kalman_trend_v1", "kalman_target", "kalman_fund",
            "kalman_v4data", "kalman_v4"):
    sys.path.insert(0, os.path.join(HERE, "..", sub))
import robust as RB  # noqa: E402
import zoo as Z  # noqa: E402
from strategy import month_end_dates  # noqa: E402
import target as TG  # noqa: E402

OVERLAY_SIGNALS = ("G", "G_dir", "E", "E_dir", "R_lvl", "R_dir", "M_lvl", "M")
LEV_TARGET = 0.20          # kalman_target pre-registered pick (20% vol target, cap TG.LMAX)

ASSETS = ["SPY", "QQQ", "TLT", "IEF", "GLD"]
NEEDED = ASSETS + ["HYG"]
MAX_STALE_BDAYS = 5
MAX_ABS_DAILY_MOVE = 0.25
NO_MACRO = (0.5, 0.0, 0.5)   # informational only; the frozen candidate is BASE["wts"]


class DataGateError(RuntimeError):
    pass


def complete_month_ends(idx: pd.DatetimeIndex):
    me = list(month_end_dates(idx))
    last = idx[-1]
    if (last + pd.offsets.BDay(1)).month == last.month:   # current month not finished
        me = me[:-1]
    return pd.DatetimeIndex(me)


def gate(prices, aux, asof: pd.Timestamp, today: pd.Timestamp | None = None):
    """Raise DataGateError when inputs are not fit for a weight decision at `asof`."""
    issues = []
    last = prices.index[-1]
    if today is not None and len(pd.bdate_range(last, today)) - 1 > MAX_STALE_BDAYS:
        issues.append(f"stale data: last close {last.date()} vs today {today.date()}")
    for c in NEEDED:
        if c not in prices or pd.isna(prices.at[asof, c]):
            issues.append(f"missing price {c} at {asof.date()}")
    for c in ("^IRX", "^TNX", "^VIX"):
        if c not in aux or pd.isna(aux.at[asof, c]):
            issues.append(f"missing {c} at {asof.date()}")
    win = prices.loc[:asof, NEEDED].iloc[-260:]
    mv = win.pct_change().abs().max()
    for c, v in mv.items():
        if v > MAX_ABS_DAILY_MOVE:
            issues.append(f"suspicious daily move {c} {v:.1%} in last 260 sessions")
    if issues:
        raise DataGateError("; ".join(issues))


def weights_at(prices, aux, dates, wts):
    comps = RB.components(prices, aux, RB.BASE, dates)
    _, sig = RB.macro_w(prices, aux, RB.BASE["credit_ma"], RB.BASE["vix"], dates, detail=True)
    tot = RB.blend(prices, comps, wts).reindex(columns=ASSETS).fillna(0.0)
    tot["CASH"] = 1 - tot.sum(axis=1)
    return tot, comps, sig


def leverage_at(ret: pd.Series, d: pd.Timestamp, target: float = LEV_TARGET):
    """Leverage decided at month-end d from candidate returns up to d only (same rule as kalman_target)."""
    x = ret.loc[:d].dropna().iloc[-63:]
    if len(x) < 63:
        return None, None
    vol = float(x.std() * np.sqrt(252))
    if not np.isfinite(vol) or vol <= 0:
        return None, vol
    return min(TG.LMAX, target / vol), vol


def levered_book(w: pd.Series, L: float) -> dict:
    exp = {c: L * float(w[c]) for c in ASSETS}
    gross = sum(exp.values())
    return {"exposure": {c: round(v, 4) for c, v in exp.items()},
            "gross_exposure": round(gross, 4),
            "cash_or_borrow": round(1 - gross, 4)}        # negative = borrowed


def regime_scores(prices, fred, upto: pd.Timestamp):
    """8-signal learned score (kalman_fund amendment 1) at every month-end up to `upto`. Point-in-time."""
    import fund as F
    gdp, cp, dgs10, m2 = fred
    dates = F.RB.decision_dates(prices.index, 0)
    dates = dates[dates <= upto]
    table = F.flag_table(gdp, cp, dgs10, dates, m2)
    share, weights = F.learned_share(prices, table, F.SIG8)
    return share, table, weights


def build(prices, aux, months=24, today=None, ret=None, fred=None):
    idx = prices.index
    me = complete_month_ends(idx)
    hist_dates = me[-months:]
    gate(prices, aux, hist_dates[-1], today)
    tot, comps, sig = weights_at(prices, aux, hist_dates, RB.BASE["wts"])
    alt, _, _ = weights_at(prices, aux, hist_dates, NO_MACRO)
    turnover = tot[ASSETS].diff().abs().sum(axis=1)
    d = hist_dates[-1]
    nxt = idx[idx.get_loc(d) + 1] if idx.get_loc(d) + 1 < len(idx) else None
    prev_tot, _, _ = weights_at(prices, aux, pd.DatetimeIndex([idx[-1]]), RB.BASE["wts"])
    for w in (tot, alt, prev_tot):
        if (w[ASSETS] < -1e-9).any().any() or (w["CASH"] < -1e-6).any():
            raise DataGateError("weights out of bounds (negative or levered)")
    rep = {
        "generated_for_last_close": str(idx[-1].date()),
        "decision": {"date": str(d.date()),
                     "trade_at_close_of": str(nxt.date()) if nxt is not None else "next session",
                     "weights": {k: round(float(v), 4) for k, v in tot.loc[d].items()},
                     "components": {k: {c: round(float(x), 4) for c, x in v.loc[d].items() if abs(x) > 1e-9}
                                    for k, v in comps.items()},
                     "macro_signals": sig[d],
                     "turnover_vs_prior_month": round(float(turnover.loc[d]), 4)},
        "preview_latest_close": {"date": str(idx[-1].date()),
                                 "weights": {k: round(float(v), 4) for k, v in prev_tot.iloc[0].items()}},
        "history": {str(t.date()): {k: round(float(v), 4) for k, v in r.items()} for t, r in tot.iterrows()},
        "history_turnover": {str(t.date()): round(float(v), 4) for t, v in turnover.dropna().items()},
        "no_macro_informational": {str(t.date()): {k: round(float(v), 4) for k, v in r.items()}
                                   for t, r in alt.tail(3).iterrows()},
    }
    if ret is not None:
        L, vol = leverage_at(ret, d)
        if L is None:
            raise DataGateError("leverage undefined: fewer than 63 candidate returns or zero vol")
        hist_L = {t: leverage_at(ret, t)[0] for t in hist_dates}
        ov = {"status": "unavailable"}
        if fred is not None:
            share, table, weights = regime_scores(prices, fred, d)
            sc = float(share.loc[d])
            cut = sc <= 1 / 3 + 1e-9
            ov = {"status": "ok", "score_spy_share": round(sc, 3), "cut_to_1x": bool(cut),
                  "signals": {k: (None if table.at[d, k] is None else bool(table.at[d, k])) for k in OVERLAY_SIGNALS},
                  "inputs": {k: (None if table.at[d, k] is None else round(float(table.at[d, k]), 4))
                             for k in ("gdp_yoy", "cp_yoy", "dgs10_chg", "dgs10_vs_3y", "m2_yoy")},
                  "weights": {k: float(v) for k, v in weights.get(d, {}).items()},
                  "history_score": {str(t.date()): round(float(share.get(t, np.nan)), 3) for t in hist_dates}}
            applied = min(L, 1.0) if cut else L
        else:
            applied = min(L, 1.0)          # fail-closed: no regime data -> no leverage
        hist_applied = {}
        for t in hist_dates:
            lt = hist_L[t]
            if lt is None:
                continue
            if fred is None:
                hist_applied[str(t.date())] = round(min(lt, 1.0), 3)
            else:
                st = ov["history_score"].get(str(t.date()), np.nan)
                hist_applied[str(t.date())] = round(min(lt, 1.0) if (np.isfinite(st) and st <= 1 / 3 + 1e-9) else lt, 3)
        rep["leverage"] = {"target_vol": LEV_TARGET, "cap": TG.LMAX, "realized_vol_63d": round(vol, 4),
                           "multiplier": round(L, 3), "applied_multiplier": round(applied, 3),
                           "overlay": ov, "book": levered_book(tot.loc[d], applied),
                           "history": {str(t.date()): round(float(hist_L[t] or np.nan), 3) for t in hist_dates},
                           "history_applied": hist_applied}
    return rep


def to_markdown(rep) -> str:
    dec = rep["decision"]
    cols = ASSETS + ["CASH"]
    L = ["# KALMAN candidate — paper weights (research only, no orders)", "",
         f"Data through {rep['generated_for_last_close']}. Candidate = 1/3 trend (Kalman-252, 10% vol) "
         "+ 1/3 macro vote + 1/3 inverse-vol risk parity. Decided at month-end close, traded next close.", "",
         f"## Current decision: {dec['date']} (trade at close of {dec['trade_at_close_of']})", "",
         "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols),
         "| " + " | ".join(f"{dec['weights'][c]:.1%}" for c in cols) + " |", "",
         "Macro signals: " + ", ".join(f"{k} {'risk-on' if v else 'risk-off'}" for k, v in dec["macro_signals"].items()),
         f"Turnover vs prior month: {dec['turnover_vs_prior_month']:.1%}", "",
         "Components (each is 1/3 of the book):", ""]
    for k, v in dec["components"].items():
        L.append(f"- {k}: " + (", ".join(f"{c} {x:.1%}" for c, x in v.items()) or "all cash"))
    lv = rep.get("leverage")
    if lv:
        b = lv["book"]
        ov = lv["overlay"]
        L += ["", f"## Leverage (20% vol target + regime cap) — applied {lv['applied_multiplier']:.2f}x", "",
              f"Candidate realized vol (63 sessions to {dec['date']}): {lv['realized_vol_63d']:.1%}; "
              f"vol-target multiplier = min({lv['cap']:.0f}, {lv['target_vol']:.0%} / vol) = {lv['multiplier']:.2f}x.", ""]
        if ov["status"] == "ok":
            sig = ", ".join(f"{k} {'on' if v else 'off' if v is not None else 'n/a'}" for k, v in ov["signals"].items())
            L += [f"Regime cap (kalman_fund, 8 signals, learned weights): score {ov['score_spy_share']:.2f} "
                  f"(cap to 1x if <= 0.33) -> {'CUT to 1x' if ov['cut_to_1x'] else 'no cut'}.", "",
                  f"Signals: {sig}.", "",
                  "Inputs: " + ", ".join(f"{k} {'n/a' if v is None else f'{v:+.2%}' if k != 'dgs10_chg' and k != 'dgs10_vs_3y' else f'{v:+.2f}pp'}"
                                         for k, v in ov["inputs"].items()) + ".", ""]
        else:
            L += ["Regime cap: FRED data unavailable -> fail-closed, leverage limited to 1x.", ""]
        L += ["Simulated only; execution route (margin / futures / leveraged ETFs) is the user's choice.", "",
              "| " + " | ".join(ASSETS) + " | Gross | Cash(+)/Borrow(-) |", "|" + "---|" * (len(ASSETS) + 2),
              "| " + " | ".join(f"{b['exposure'][c]:.1%}" for c in ASSETS)
              + f" | {b['gross_exposure']:.1%} | {b['cash_or_borrow']:.1%} |"]
    p = rep["preview_latest_close"]
    L += ["", f"## Preview if decided at latest close {p['date']} (not a decision)", "",
          "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols),
          "| " + " | ".join(f"{p['weights'][c]:.1%}" for c in cols) + " |", "",
          "## History (month-end decisions)", "", "| Date | " + " | ".join(cols) + " | Turnover |",
          "|---|" + "---|" * (len(cols) + 1)]
    lh = (lv or {}).get("history", {})
    la = (lv or {}).get("history_applied", {})
    if lh:
        L[-2] += " Vol-target lev | Applied lev |"; L[-1] += "---|---|"
    for t, w in reversed(list(rep["history"].items())):
        to = rep["history_turnover"].get(t)
        row = f"| {t} | " + " | ".join(f"{w[c]:.1%}" for c in cols) + f" | {'' if to is None else f'{to:.1%}'} |"
        if lh:
            row += f" {lh.get(t, float('nan')):.2f}x | {la.get(t, float('nan')):.2f}x |"
        L.append(row)
    L += ["", "Informational only: the same book without the macro leg (1/2 trend + 1/2 risk parity), last 3 months.", "",
          "| Date | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for t, w in rep["no_macro_informational"].items():
        L.append(f"| {t} | " + " | ".join(f"{w[c]:.1%}" for c in cols) + " |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    ap.add_argument("--md")
    ap.add_argument("--months", type=int, default=24)
    a = ap.parse_args(argv)
    prices, aux, cash = Z.load()
    ret = RB.run(prices, aux, cash, RB.BASE, start="2002-06-01")["ret"]
    fred = None
    key = (os.environ.get("FRED_API_KEY") or "").strip()
    if key:
        try:
            import fund as F
            gdp, cp, dgs10, m2, _ = F.load_fred(key)
            fred = (gdp, cp, dgs10, m2)
        except Exception as e:  # noqa: BLE001  (message never contains the key)
            print(f"regime data unavailable ({type(e).__name__}); leverage limited to 1x")
    else:
        print("FRED_API_KEY not set; leverage limited to 1x")
    try:
        rep = build(prices, aux, a.months, today=pd.Timestamp.today().normalize(), ret=ret, fred=fred)
    except DataGateError as e:
        print(f"FAIL-CLOSED: {e}")
        raise SystemExit(2)
    md = to_markdown(rep)
    print("KALMAN_PAPER_BEGIN"); print(md); print("KALMAN_PAPER_END")
    if a.json:
        open(a.json, "w").write(json.dumps(rep, indent=1))
    if a.md:
        open(a.md, "w").write(md)


if __name__ == "__main__":
    main()
