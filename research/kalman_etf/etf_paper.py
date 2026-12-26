"""E1 ETF blend, forward paper record with SPY and 60/40 beside it. Rules: E1_PREREG.md. No orders, no keys.

State (under --state):
  etf/state.json     account values and weights; the only file the next run reads
  etf/history.csv    one row per recorded US session
  etf/decisions.csv  one row per monthly trade
  etf/summary.json   what the KALMAN app shows

Usage: python etf_paper.py --state <dir>
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "kalman_paper"))
import weights as W  # noqa: E402  (the frozen candidate and its data gate)

ASSETS = W.ASSETS
AUX = ["^IRX", "^TNX", "^VIX"]
RULES = {
    "name": "E1 ETF blend",
    "accounts": {"E1-BLEND": "kalman_robust BASE", "B-SPY": {"SPY": 1.0}, "B-6040": {"SPY": 0.6, "IEF": 0.4}},
    "candidate": {k: list(v) if isinstance(v, tuple) else v for k, v in W.RB.BASE.items()},
    "initial_usd": 10_000, "cost_bps": 10, "rebalance": {"E1-BLEND": "monthly", "B-SPY": "never", "B-6040": "monthly"},
    "decide": "last close of month", "trade": "next session close", "max_abs_daily_move": 0.25,
    "reviews": ["2027-12-31", "2029-12-31"],
}
DIGEST = hashlib.sha256(json.dumps(RULES, sort_keys=True).encode()).hexdigest()
FIXED = {"B-SPY": {"SPY": 1.0}, "B-6040": {"SPY": 0.6, "IEF": 0.4}}
IDS = list(RULES["accounts"])
Z_FMT = "%Y-%m-%dT%H:%M:%SZ"


class Stop(RuntimeError):
    """Data or rules are not fit; nothing is recorded."""


def download() -> pd.DataFrame:
    import yfinance as yf
    want = W.NEEDED + AUX
    get = lambda t: yf.download(t, start="2000-01-01", auto_adjust=True, progress=False, threads=False)["Close"]  # noqa: E731
    df = get(want)
    for c in [c for c in want if c not in df or df[c].notna().sum() == 0]:  # one retry each
        extra = get([c])
        if len(extra):
            df[c] = extra[c] if c in extra else extra
    return df


def prepare(raw: pd.DataFrame, now: datetime):
    """Same frames as kalman_zoo.load, limited to the needed series and to finished sessions."""
    missing = [c for c in W.NEEDED + AUX if c not in raw or raw[c].notna().sum() == 0]
    if missing:
        raise Stop(f"no data for {missing}")
    df = raw.sort_index()
    df = df[~df.index.duplicated()]
    df = df.reindex(df["SPY"].dropna().index)
    df = df[df.index < pd.Timestamp(now.date())]  # a session is over after 00:00 UTC of the next day
    late = [c for c in AUX if (df.index[-1] - df[c].last_valid_index()).days > 7]
    if late:
        raise Stop(f"stale {late}")
    aux = df[AUX].ffill()
    return df[W.NEEDED], aux, (aux["^IRX"] / 100 / 252).shift(1).fillna(0.0)


def decide(prices, aux, d) -> dict:
    """E1 weights at month-end d, from data up to d only."""
    p, a = prices.loc[:d], aux.loc[:d]
    try:
        W.gate(p, a, d)
    except W.DataGateError as e:
        raise Stop(str(e)) from e
    tot, _, sig = W.weights_at(p, a, pd.DatetimeIndex([d]), W.RB.BASE["wts"])
    w = {c: float(tot.at[d, c]) for c in ASSETS}
    if min(w.values()) < -1e-9 or sum(w.values()) > 1 + 1e-6:
        raise Stop(f"weights out of bounds at {d.date()}")
    return {"decided": str(d.date()), "weights": w, "signals": sig[d]}


def new_state(now: datetime) -> dict:
    return {"schema": "kalman-etf-state/1", "rules_digest": DIGEST, "registered_utc": now.strftime(Z_FMT),
            "last_session": None, "accounts": {}, "decision": None, "decisions": [], "history": []}


def step(acct: dict, ret: dict, cash_ret: float, target: dict | None) -> float:
    """One session: earn, then trade to `target` if given. Returns turnover. Mirrors strategy.backtest."""
    w = acct["weights"]
    port = sum(w[c] * ret[c] for c in ASSETS) + (1 - sum(w.values())) * cash_ret
    w = {c: w[c] * (1 + ret[c]) / (1 + port) for c in ASSETS}
    turn = 0.0
    if target is not None:
        new = {c: float(target.get(c, 0.0)) for c in ASSETS}
        turn, w = sum(abs(new[c] - w[c]) for c in ASSETS), new
    value = acct["value"] * (1 + port)
    cost = value * turn * RULES["cost_bps"] / 1e4
    acct.update(value=value - cost, weights=w, cost=acct["cost"] + cost)
    acct["peak"] = max(acct["peak"], acct["value"])
    acct["max_dd"] = min(acct["max_dd"], acct["value"] / acct["peak"] - 1)
    return turn


def advance(state: dict, prices, aux, cash, now: datetime) -> dict:
    """Return a new state with every finished, unrecorded session added; raises Stop without side effects."""
    if state["rules_digest"] != DIGEST:
        raise Stop("rules changed after registration: open a new account instead")
    s = json.loads(json.dumps(state))
    idx = prices.index
    if len(pd.bdate_range(idx[-1], pd.Timestamp(now.date()))) - 1 > W.MAX_STALE_BDAYS:
        raise Stop(f"stale data: last close {idx[-1].date()}")
    if s["last_session"]:
        if pd.Timestamp(s["last_session"]) not in idx:
            raise Stop(f"recorded session {s['last_session']} is missing from the data")
        todo = idx[idx > pd.Timestamp(s["last_session"])]
    else:
        reg = datetime.strptime(s["registered_utc"], Z_FMT)
        todo = idx[[t.to_pydatetime() + timedelta(hours=14) > reg for t in idx]]  # US sessions open after 14:00 UTC or 13:30 in summer
    for t in todo:
        prev = idx[idx.get_loc(t) - 1]
        first = not s["accounts"]
        if prices.loc[[prev, t], ASSETS].isna().any().any():
            raise Stop(f"missing price at {t.date()}")
        ret = {c: float(prices.at[t, c] / prices.at[prev, c] - 1) for c in ASSETS}
        if max(map(abs, ret.values())) > RULES["max_abs_daily_move"]:
            raise Stop(f"suspicious daily move at {t.date()}")
        if first:
            ret = dict.fromkeys(ASSETS, 0.0)  # cash until this close
            s["accounts"] = {i: {"value": float(RULES["initial_usd"]), "weights": dict.fromkeys(ASSETS, 0.0), "cost": 0.0,
                                 "peak": float(RULES["initial_usd"]), "max_dd": 0.0} for i in IDS}
        monthly = first or prev.month != t.month
        if monthly:
            before = idx[idx < t]
            d = before[before.month != t.month][-1]
            s["decision"] = {**decide(prices, aux, d), "traded": str(t.date())}
        for i in IDS:
            target = None
            if first or (monthly and RULES["rebalance"][i] == "monthly"):
                target = s["decision"]["weights"] if i == "E1-BLEND" else FIXED[i]
            turn = step(s["accounts"][i], ret, 0.0 if first else float(cash.at[t]), target)
            if i == "E1-BLEND" and monthly:
                s["decision"]["turnover"] = turn
        if monthly:
            s["decisions"].append(s["decision"])
        s["last_session"] = str(t.date())
        s["history"].append([s["last_session"], *(round(s["accounts"][i]["value"], 2) for i in IDS)])
    return s


def summary(s: dict, now: datetime, error: str | None, prices=None, aux=None) -> dict:
    names = {"E1-BLEND": "ETF 혼합", "B-SPY": "S&P 500 (SPY)", "B-6040": "주식 60 / 채권 40"}
    out = {"schema": "kalman-etf/1", "paper_only": True, "actual_orders": 0, "checked_utc": now.strftime(Z_FMT),
           "registered_utc": s["registered_utc"], "started": s["history"][0][0] if s["history"] else None,
           "last_session": s["last_session"], "sessions": len(s["history"]), "initial_usd": RULES["initial_usd"],
           "reviews": RULES["reviews"], "decisions": len(s["decisions"]), "error": error,
           "accounts": [{"id": i, "name": names[i], "value_usd": round(a["value"], 2),
                         "return_pct": round((a["value"] / RULES["initial_usd"] - 1) * 100, 3),
                         "max_dd_pct": round(a["max_dd"] * 100, 3), "cost_usd": round(a["cost"], 2),
                         "weights": {**{c: round(v, 4) for c, v in a["weights"].items()}, "CASH": round(1 - sum(a["weights"].values()), 4)}}
                        for i, a in s["accounts"].items()],
           "decision": None, "upcoming": None, "history": s["history"][-260:]}
    show = lambda d: {**d, "weights": {**{c: round(v, 4) for c, v in d["weights"].items()}, "CASH": round(1 - sum(d["weights"].values()), 4)}}  # noqa: E731
    if s["decision"]:
        out["decision"] = show(s["decision"])
    if prices is not None and not error:  # a month-end decision that has not been traded yet
        d = W.complete_month_ends(prices.index)[-1]
        if not s["decision"] or str(d.date()) > s["decision"]["decided"]:
            out["upcoming"] = show(decide(prices, aux, d))
    return out


def write(folder: Path, s: dict, summ: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)

    def put(name, text):
        tmp = folder / (name + ".tmp")
        tmp.write_text(text, encoding="utf-8", newline="\n")
        tmp.replace(folder / name)

    def table(head, rows):
        import io
        f = io.StringIO()
        csv.writer(f, lineterminator="\n").writerows([head, *rows])
        return f.getvalue()

    put("history.csv", table(["session", *IDS], s["history"]))
    put("decisions.csv", table(["decided", "traded", *ASSETS, "CASH", "turnover"],
                               [[d["decided"], d["traded"], *(round(d["weights"][c], 4) for c in ASSETS),
                                 round(1 - sum(d["weights"].values()), 4), round(d["turnover"], 4)] for d in s["decisions"]]))
    put("summary.json", json.dumps(summ, ensure_ascii=False, indent=1) + "\n")
    put("state.json", json.dumps(s, indent=1) + "\n")


def run(root: Path, raw, now: datetime) -> int:
    """`raw` is a function returning the closes. Exit code 0 = fine, 2 = stopped (the error is shown in the app)."""
    folder = root / "etf"
    path = folder / "state.json"
    s = json.loads(path.read_text(encoding="utf-8")) if path.exists() else new_state(now)
    try:
        if s["rules_digest"] != DIGEST:
            raise Stop("rules changed after registration: open a new account instead")
        prices, aux, cash = prepare(raw(), now)
        s2 = advance(s, prices, aux, cash, now)
        summ = summary(s2, now, None, prices, aux)
    except Exception as e:  # noqa: BLE001  any failure leaves the ledger as it was
        write(folder, s, summary(s, now, f"{type(e).__name__}: {e}"[:300]))
        print(f"STOPPED, nothing recorded: {e}")
        return 2
    write(folder, s2, summ)
    print(json.dumps({k: v for k, v in summ.items() if k != "history"}, ensure_ascii=False, indent=1))
    return 0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    raise SystemExit(run(Path(ap.parse_args().state), download, datetime.now(timezone.utc).replace(tzinfo=None)))


if __name__ == "__main__":
    main()
