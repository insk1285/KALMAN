"""Macro regime study. Rules, tests and pass marks are frozen in PROTOCOL.md. Research only, no orders.

Usage: python study.py --data <dir written by fetch.py> --out results.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PROTOCOL_SHA = "990f702166abd6d372e70cff9f8884c614f72a7a1153eaf2b9a8b149796de660"
COINS = ["BTC", "ETH", "XRP", "SOL"]
STEP, LEVELS, UNIT, FEE, CAPITAL, DAYS = 0.03, 10, 20_000.0, 0.0005, 250_000.0, 90
SHIFTS, BOOT = 100, 10_000
GATES = ["GB_down_high", "GCa_any_down", "GCb_rates", "GCc_flow"]


# ------------------------------------------------------------------ rate cycle
def target_series(old: pd.Series, upper: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Daily target (upper bound after 2008-12-15) and its midpoint."""
    t = pd.concat([old[old.index < upper.index[0]], upper]).asfreq("D").ffill()
    mid = t.where(t.index < upper.index[0], t - 0.125)
    return t, mid


def rate_cycle(target: pd.Series) -> pd.DataFrame:
    """Per day: direction, streak, days since streak start and last change, cumulative change, phase."""
    ch = target.diff().fillna(0).to_numpy()
    d = n = since0 = since1 = 0
    cum = 0.0
    rows = []
    for x in ch:
        since0, since1 = since0 + 1, since1 + 1
        if abs(x) > 1e-9:
            s = 1 if x > 0 else -1
            if s == d:
                n, cum = n + 1, cum + x
            else:
                d, n, cum, since0 = s, 1, x, 0
            since1 = 0
        if d == 0 or since1 > 180:
            phase = "HOLD"
        else:
            phase = ("HIKE" if d > 0 else "CUT") + ("_EARLY" if n <= 3 else "_LATE")
        rows.append((d, n, since0, since1, cum, phase))
    return pd.DataFrame(rows, index=target.index, columns=["dir", "streak", "days_streak", "days_last", "cum", "phase"])


# ------------------------------------------------------------------ market regime
def market_regime(close: pd.Series) -> pd.DataFrame:
    sma = close.rolling(200).mean()
    slope = sma - sma.shift(20)
    trend = pd.Series("SIDE", index=close.index).mask((close > sma) & (slope > 0), "UP").mask((close < sma) & (slope < 0), "DOWN")
    vol = np.log(close).diff().rolling(20).std()
    med = vol.rolling(365, min_periods=180).median()
    high = pd.Series("LOW", index=close.index).mask(vol > med, "HIGH")
    ok = slope.notna() & med.notna()
    out = pd.DataFrame({"trend": trend.where(ok), "vol": high.where(ok)})
    out["cell"] = out["trend"] + "-" + out["vol"]
    return out


# ------------------------------------------------------------------ statistics
def shift_p(labels: np.ndarray, y: np.ndarray, stat, min_shift: int, side: int) -> tuple[float, float]:
    """Circular-shift p-value. side: 1 = large is evidence, -1 = small, 0 = two-sided."""
    obs = stat(labels, y)
    null = np.array([stat(np.roll(labels, k), y) for k in range(min_shift, len(y) - min_shift + 1)])
    null = null[np.isfinite(null)]
    hit = {1: null >= obs, -1: null <= obs, 0: np.abs(null) >= abs(obs)}[side]
    return float(obs), float((1 + hit.sum()) / (1 + len(null)))


def mean_gap(a, b=None):
    """Statistic: mean(y | label==a) - mean(y | label==b, or every other label)."""
    def f(lab, y):
        m1, m2 = lab == a, (lab == b) if b is not None else (lab != a)
        return y[m1].mean() - y[m2].mean() if m1.any() and m2.any() else np.nan
    return f


def between(lab, y):
    return sum((lab == g).sum() * (y[lab == g].mean() - y.mean()) ** 2 for g in np.unique(lab)) / len(y)


def corr(x, y):
    return np.corrcoef(x, y)[0, 1]


def block_boot_p(x: np.ndarray, block: int, seed: int = 7) -> dict:
    """Moving-block bootstrap of the mean; one-sided p for mean > 0 (null = centred data)."""
    rng = np.random.default_rng(seed)
    n, k = len(x), int(np.ceil(len(x) / block))
    st = rng.integers(0, n - block + 1, (BOOT, k))
    idx = (st[:, :, None] + np.arange(block)).reshape(BOOT, -1)[:, :n]
    m = x[idx].mean(1)
    return {"mean": float(x.mean()), "p": float((1 + (m - x.mean() >= x.mean()).sum()) / (1 + BOOT)),
            "ci90": [float(v) for v in np.quantile(m, [.05, .95])]}


# ------------------------------------------------------------------ grid
def simulate(utc: np.ndarray, o, h, l, c, starts: np.ndarray, gate: np.ndarray, day0: int) -> np.ndarray:
    """90-day return of a fresh ladder for every gate variant and start (nan if not testable).

    gate[v, d] is True when new buys are allowed on epoch day day0 + d. One transition per level per
    candle, sells first, so an order placed at a candle's close is first eligible in the next candle.
    """
    V, S = gate.shape[0], len(starts)
    out = np.full((V, S), np.nan)
    held = np.zeros((V, 0, LEVELS), bool)
    qty = np.zeros((V, 0, LEVELS))
    cash = np.zeros((V, 0))
    buy = np.zeros((0, LEVELS))
    sell = np.zeros((0, LEVELS))
    live: list[int] = []
    k = np.arange(1, LEVELS + 1)
    nxt = int(np.searchsorted(starts, utc[0]))
    prev_on, cur_day, first = None, None, None
    on = gate[:, 0]
    last_close = c[0]
    data_end = utc[-1] + 600
    for i in range(len(utc)):
        t = utc[i]
        while live and t >= starts[live[0]] + DAYS * 86400:
            j = live.pop(0)
            out[:, j] = (cash[:, 0] + (qty[:, 0] * held[:, 0]).sum(1) * last_close * (1 - FEE)) / CAPITAL - 1
            held, qty, cash, buy, sell = held[:, 1:], qty[:, 1:], cash[:, 1:], buy[1:], sell[1:]
        while nxt < S and t >= starts[nxt]:
            if t < starts[nxt] + 86400:
                a = o[i]
                live.append(nxt)
                buy = np.vstack([buy, a * (1 - STEP * k)])
                sell = np.vstack([sell, a * (1 - STEP * (k - 1))])
                held = np.concatenate([held, np.zeros((V, 1, LEVELS), bool)], 1)
                qty = np.concatenate([qty, np.zeros((V, 1, LEVELS))], 1)
                cash = np.concatenate([cash, np.full((V, 1), CAPITAL)], 1)
            nxt += 1
        day = t // 86400
        first = None
        if day != cur_day:
            prev_on, on, cur_day = on, gate[:, day - day0], day
            first = on & ~prev_on
        if live:
            up, dn = h[i] > sell, l[i] < buy
            s = held & up if up.any() else None
            b = ~held & dn & on[:, None, None] if dn.any() else None
            if s is not None and s.any():
                v, a, lv = np.nonzero(s)
                np.add.at(cash, (v, a), qty[v, a, lv] * sell[a, lv] * (1 - FEE))
                held[v, a, lv] = False
            if b is not None and b.any():
                v, a, lv = np.nonzero(b)
                px = buy[a, lv]
                if first is not None:
                    px = np.where(first[v], np.minimum(px, o[i]), px)
                qty[v, a, lv] = UNIT / px
                held[v, a, lv] = True
                np.add.at(cash, (v, a), -UNIT * (1 + FEE))
        last_close = c[i]
    for a, j in enumerate(live):
        if data_end >= starts[j] + DAYS * 86400:
            out[:, j] = (cash[:, a] + (qty[:, a] * held[:, a]).sum(1) * last_close * (1 - FEE)) / CAPITAL - 1
    return out


def epoch(ix) -> np.ndarray:
    return ((pd.DatetimeIndex(ix) - pd.Timestamp("1970-01-01")) // pd.Timedelta(seconds=1)).to_numpy()


def run_coin(args):
    path, starts, gate, day0 = args
    d = pd.read_csv(path)
    utc = epoch(pd.to_datetime(d["utc"]))
    keep = (utc >= starts[0]) & (utc // 86400 < day0 + gate.shape[1])
    a = [d[x].to_numpy(float)[keep] for x in ("open", "high", "low", "close")]
    return simulate(utc[keep], *a, starts, gate, day0)


# ------------------------------------------------------------------ study
def fred(root: Path, sid: str) -> pd.Series:
    s = pd.read_csv(root / f"{sid}.csv", index_col=0, parse_dates=True).iloc[:, 0]
    return pd.to_numeric(s, errors="coerce").dropna()


def daily_lag(s: pd.Series, days: pd.DatetimeIndex) -> pd.Series:
    """Latest value dated strictly before each day."""
    full = pd.date_range(min(s.index[0], days[0]) - pd.Timedelta(days=1), days[-1])
    return s.reindex(full).ffill().shift(1).reindex(days)


def summary_by(lab, y) -> dict:
    return {str(g): {"n": int((lab == g).sum()), "mean_pct": round(float(y[lab == g].mean()) * 100, 2)} for g in np.unique(lab)}


def save(path: str, res: dict) -> None:
    Path(path).write_text(json.dumps(res, indent=1, ensure_ascii=False, default=lambda v: v.item()) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in res.items() if k != "data"}, indent=1, default=lambda v: v.item()))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--part", choices=["macro", "grid", "all"], default="all")
    a = ap.parse_args()
    if hashlib.sha256((HERE / "PROTOCOL.md").read_bytes()).hexdigest() != PROTOCOL_SHA:
        raise SystemExit("PROTOCOL.md changed after it was frozen")
    root = Path(a.data)
    res: dict = {"protocol_sha256": PROTOCOL_SHA, "data": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.glob("*.*"))
                                                            if p.suffix in (".csv", ".json") and p.name != "manifest.json"}}

    # rates and Nasdaq
    target, mid = target_series(fred(root, "DFEDTAR"), fred(root, "DFEDTARU"))
    cyc = rate_cycle(target)
    ndq, dgs2 = fred(root, "NASDAQCOM"), fred(root, "DGS2")
    ndq = ndq[ndq.index >= "1993-06-01"]
    ses = ndq.index
    gap_raw = (dgs2 - mid.reindex(dgs2.index)).dropna()
    d63, d21 = gap_raw.diff(63), gap_raw.diff(21)
    res["rates_now"] = {**{k: (v.item() if hasattr(v, "item") else v) for k, v in cyc.iloc[-1].items()},
                        "date": str(cyc.index[-1].date()), "target": float(target.iloc[-1]), "dgs2": float(dgs2.iloc[-1]),
                        "gap": round(float(gap_raw.iloc[-1]), 3), "gap_chg21": round(float(d21.iloc[-1]), 3), "gap_chg63": round(float(d63.iloc[-1]), 3)}
    res["streaks"] = [{"first": str(t.date()), "dir": int(r["dir"]), "changes": int(cyc.loc[t:, "streak"][(cyc.loc[t:, "days_streak"].diff() < 0).cumsum() == 0].max())}
                      for t, r in cyc[(cyc["streak"] == 1) & (cyc["days_last"] == 0) & (cyc.index >= "1994")].iterrows()]

    moves = []
    for s in res["streaks"]:
        i = dgs2.index.searchsorted(pd.Timestamp(s["first"]))
        if i + 63 < len(dgs2):
            b, f = dgs2.iloc[i - 1] - dgs2.iloc[i - 64], dgs2.iloc[i + 63] - dgs2.iloc[i - 1]
            moves.append({**s, "before": round(float(b), 2), "after": round(float(f), 2), "earlier": bool(abs(b) > abs(f))})
    share = float(np.mean([m["earlier"] for m in moves]))
    res["H1a"] = {"moves": moves, "share": share, "pass": share >= 2 / 3}

    me = pd.Series(ses, index=ses).groupby([ses.year, ses.month]).last()
    me = pd.DatetimeIndex(me[(me >= "1994-01-01")])
    pos = ses.get_indexer(me)

    def fwd(n):
        return np.array([ndq.iloc[p + n] / ndq.iloc[p] - 1 if p + n < len(ndq) else np.nan for p in pos])

    f63, f126 = fwd(63), fwd(126)
    x = daily_lag(d63, me).to_numpy()
    ok = np.isfinite(x) & np.isfinite(f63)
    r, p = shift_p(x[ok], f63[ok], corr, 12, 0)
    res["H1b"] = {"n": int(ok.sum()), "corr": r, "p": p, "pass": p < .05}

    lr = np.log(ndq).diff()
    v63 = lr.rolling(63).std()
    ev = cyc[(cyc["days_last"] == 0) & (cyc["streak"] >= 1) & (cyc.index >= "1994-01-01")]
    streak, move = [], []
    for t, row in ev.iterrows():
        i = ses.searchsorted(t)
        if i + 1 < len(ses):
            streak.append(row["streak"])
            move.append(abs(np.log(ndq.iloc[i + 1] / ndq.iloc[i - 2])) / v63.iloc[i - 2])
    rs, rm = pd.Series(streak).rank().to_numpy(), pd.Series(move).rank().to_numpy()
    rng = np.random.default_rng(7)
    obs = corr(rs, rm)
    null = np.array([corr(rng.permutation(rs), rm) for _ in range(BOOT)])
    p = float((1 + (null <= obs).sum()) / (1 + BOOT))
    res["H2"] = {"n": len(rs), "spearman": float(obs), "p": p, "pass": p < .05}

    phase = daily_lag(cyc["phase"], me).to_numpy(str)
    drop = daily_lag(target.reindex(ses, method="ffill").diff(126), me).to_numpy()
    cut = np.char.startswith(phase, "CUT")
    lab = np.where(cut & (drop <= -1 + 1e-9), "FAST", np.where(cut, "SLOW", "NO"))
    ok = np.isfinite(f126)
    d, p = shift_p(lab[ok], f126[ok], mean_gap("FAST", "SLOW"), 12, -1)
    res["H3"] = {"groups": summary_by(lab[ok], f126[ok]), "diff": d, "p": p, "pass": p < .05}

    # BTC
    btc = pd.read_csv(root / "BTC_1d.csv", index_col=0, parse_dates=True)["close"].asfreq("D").ffill()
    reg = market_regime(btc)
    days = pd.date_range(btc.index[0], btc.index[-1] + pd.Timedelta(days=1))
    lag = pd.DataFrame({k: daily_lag(reg[k], days) for k in reg})
    raw = json.loads((root / "stablecoins.json").read_text())
    stable = pd.Series({pd.Timestamp(int(q["date"]), unit="s").normalize(): q["totalCirculatingUSD"]["peggedUSD"] for q in raw}).astype(float)
    stable = stable[~stable.index.duplicated(keep="last")].asfreq("D").ffill()
    flow = stable.pct_change(30)
    lag["phase"], lag["gap63"], lag["flow"] = daily_lag(cyc["phase"], days), daily_lag(d63, days), daily_lag(flow, days)
    lag = lag[lag["cell"].notna()]
    now = lag.iloc[-1]
    res["regime_now"] = {"decision_day": str(lag.index[-1].date()), **{k: (round(float(v), 4) if isinstance(v, float) else v) for k, v in now.items()}}
    res["regime_share"] = {k: round(float(v), 3) for k, v in lag["cell"].value_counts(normalize=True).items()}

    wk = lag.index[lag.index.dayofweek == 0]
    price = btc.shift(1).reindex(days)  # last close before the decision day
    bf = {n: (price.shift(-n) / price - 1).reindex(wk).to_numpy() for n in (30, 90)}
    fv = pd.Series(np.log(price).diff().rolling(30).std().shift(-30) * np.sqrt(365), index=days).reindex(wk).to_numpy()
    w = lag.loc[wk]
    ok = np.isfinite(bf[30])
    d, p = shift_p(w["vol"].to_numpy(str)[ok], fv[ok], mean_gap("HIGH"), 26, 1)
    res["M1"] = {"groups": summary_by(w["vol"].to_numpy(str)[ok], fv[ok]), "diff": d, "p": p, "pass": p < .05}
    tr = w["trend"].to_numpy(str)
    d, p = shift_p(tr[ok], bf[30][ok], mean_gap("UP", "DOWN"), 26, 1)
    res["M2"] = {"groups": summary_by(tr[ok], bf[30][ok]), "cells": summary_by(w["cell"].to_numpy(str)[ok], bf[30][ok]), "diff": d, "p": p, "pass": p < .05}

    ok63 = np.isfinite(f63)
    s, p = shift_p(phase[ok63], f63[ok63], between, 12, 1)
    ng = summary_by(phase[ok63], f63[ok63])
    ok90 = np.isfinite(bf[90])
    bg = summary_by(w["phase"].to_numpy(str)[ok90], bf[90][ok90])
    com = [g for g in ng if g in bg]
    rho = float(pd.Series([ng[g]["mean_pct"] for g in com]).rank().corr(pd.Series([bg[g]["mean_pct"] for g in com]).rank()))
    res["H4"] = {"nasdaq_63s": ng, "btc_90d": bg, "p": p, "rank_corr": rho, "pass": p < .05 and rho > 0}

    fl = w["flow"].to_numpy(float)
    ok = np.isfinite(fl) & np.isfinite(bf[30])
    r, p = shift_p(fl[ok], bf[30][ok], corr, 26, 0)
    past = (price / price.shift(30) - 1).reindex(wk).to_numpy()
    nextflow = daily_lag(flow, pd.date_range(days[0], days[-1])).shift(-30).reindex(wk).to_numpy()
    ok2 = np.isfinite(past) & np.isfinite(nextflow)
    r2, p2 = shift_p(past[ok2], nextflow[ok2], corr, 26, 0)
    res["F1"] = {"n": int(ok.sum()), "corr": r, "p": p, "pass": p < .05, "reverse_corr": r2, "reverse_p": p2,
                 "same_time_corr": float(corr(past[ok], fl[ok]))}

    if a.part == "macro":
        return save(a.out, res)
    if a.part == "grid":
        res = {k: res[k] for k in ("protocol_sha256", "data")}

    # grid
    span = pd.date_range(lag.index[0], lag.index[-1])
    L = lag.reindex(span).ffill()
    dh = (L["cell"] == "DOWN-HIGH").to_numpy()
    pauses = {"GB_down_high": dh, "GCa_any_down": (L["trend"] == "DOWN").to_numpy(),
              "GCb_rates": dh | (L["phase"].str.startswith("HIKE") & (L["gap63"] > 0)).to_numpy(),
              "GCc_flow": dh | (L["flow"] < 0).to_numpy()}
    shifts = np.linspace(182, len(span) - 182, SHIFTS).astype(int)
    var = [np.zeros(len(span), bool)] + [pauses[g] for g in GATES] + [np.roll(pauses[g], k) for g in GATES for k in shifts]
    gate = ~np.array(var)
    starts = epoch(span[span.dayofweek == 0])
    day0 = int(epoch(span[:1])[0] // 86400)
    with ProcessPoolExecutor(4) as ex:
        sims = np.array(list(ex.map(run_coin, [(root / f"{c}_10m.csv", starts, gate, day0) for c in COINS])))
    use = np.isfinite(sims[:, 0]).any(0)
    sims, st = sims[:, :, use], pd.to_datetime(starts[use], unit="s")
    port = np.nanmean(sims, axis=0)
    base = port[0]
    cell = L["cell"].reindex(st).to_numpy(str)
    d, p = shift_p(cell, base, mean_gap("DOWN-HIGH"), 26, -1)
    res["GA"] = {"starts": len(st), "first": str(st[0].date()), "last": str(st[-1].date()),
                 "groups": {g: {"n": int((cell == g).sum()), "mean_pct": round(float(base[cell == g].mean()) * 100, 2),
                                "p5_pct": round(float(np.quantile(base[cell == g], .05)) * 100, 2),
                                "loss_share": round(float((base[cell == g] < 0).mean()), 2)} for g in np.unique(cell)},
                 "all_mean_pct": round(float(base.mean()) * 100, 2), "all_p5_pct": round(float(np.quantile(base, .05)) * 100, 2),
                 "all_worst_pct": round(float(base.min()) * 100, 2), "loss_share": round(float((base < 0).mean()), 2),
                 "beat_3pct_deposit_share": round(float((base > .03 * 90 / 365).mean()), 2),
                 "coin_mean_pct": {c: round(float(np.nanmean(sims[i, 0])) * 100, 2) for i, c in enumerate(COINS)},
                 "diff": d, "p": p, "pass": p < .05}
    half = len(st) // 2
    for i, g in enumerate(GATES):
        gain = port[1 + i] - base
        a0 = 1 + len(GATES) + i * SHIFTS
        sg = (port[a0:a0 + SHIFTS] - base).mean(1)
        bb = block_boot_p(gain, 26)
        ps = float((1 + (sg >= gain.mean()).sum()) / (1 + SHIFTS))
        coin = {c: round(float(np.nanmean(sims[j, 1 + i] - sims[j, 0])) * 100, 3) for j, c in enumerate(COINS)}
        lim = .05 if i == 0 else .05 / 3
        chk = {"mean_gain": bb["mean"] > 0 and bb["p"] < lim, "beats_shifted": ps < lim,
               "both_halves": bool(gain[:half].mean() > 0 and gain[half:].mean() > 0),
               "p5_better": bool(np.quantile(port[1 + i], .05) > np.quantile(base, .05)),
               "coins": sum(v > 0 for v in coin.values()) >= 3}
        res[g] = {"pause_share": round(float(pauses[g].mean()), 3), "mean_gain_pct": round(bb["mean"] * 100, 3), "boot_p": bb["p"],
                  "ci90_pct": [round(v * 100, 3) for v in bb["ci90"]], "shift_p": ps, "shifted_mean_gain_pct": round(float(sg.mean()) * 100, 3),
                  "halves_pct": [round(float(gain[:half].mean()) * 100, 3), round(float(gain[half:].mean()) * 100, 3)],
                  "mean_pct": round(float(port[1 + i].mean()) * 100, 2), "p5_pct": round(float(np.quantile(port[1 + i], .05)) * 100, 2),
                  "worst_pct": round(float(port[1 + i].min()) * 100, 2), "coins_pct": coin, "checks": chk, "pass": all(chk.values())}
    save(a.out, res)


if __name__ == "__main__":
    main()
