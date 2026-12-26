import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

import etf_paper as m
from strategy import backtest

IDX = pd.bdate_range("2023-01-02", "2026-06-30").drop([pd.Timestamp("2026-04-03"), pd.Timestamp("2026-05-29")])  # holidays, one at a month end


def closes(seed=0):
    r = np.random.default_rng(seed)
    x = pd.DataFrame(100 * np.exp(r.normal(.0003, .01, (len(IDX), 6)).cumsum(0)), index=IDX, columns=m.W.NEEDED)
    for c, v in (("^IRX", 4.0), ("^TNX", 4.2), ("^VIX", 18.0)):
        x[c] = v + r.normal(0, .02, len(IDX)).cumsum()
    return x


RAW = closes()
REG = datetime(2026, 1, 17, 5)  # a Saturday; Monday the 19th is the first session


def at(day, hour=1):
    return datetime.fromisoformat(day) + timedelta(hours=hour)


class E1(unittest.TestCase):
    def go(self, state, now, raw=RAW):
        p, a, c = m.prepare(raw, now)
        return m.advance(state, p, a, c, now)

    def test_matches_the_research_backtest(self):
        s = self.go(m.new_state(REG), at("2026-07-01"))
        p, a, c = m.prepare(RAW, at("2026-07-01"))
        start = p.index.get_loc(pd.Timestamp("2026-01-19"))
        ends = [d for d in m.W.month_end_dates(p.index) if pd.Timestamp("2026-01-01") < d < p.index[-1]]
        dec, _, _ = m.W.weights_at(p, a, pd.DatetimeIndex([pd.Timestamp("2025-12-31"), *ends]), m.W.RB.BASE["wts"])
        dec.index = pd.DatetimeIndex([p.index[start - 1], *ends])  # the first decision trades on the start day
        for i, d in (("E1-BLEND", dec[m.ASSETS]), ("B-6040", pd.DataFrame([m.FIXED["B-6040"]] * len(dec), index=dec.index)),
                     ("B-SPY", pd.DataFrame([{"SPY": 1.0}], index=dec.index[:1]))):
            ret = backtest(p[m.ASSETS], d, 10, c)["ret"]
            np.testing.assert_allclose([h[1 + m.IDS.index(i)] for h in s["history"]], 10_000 * (1 + ret).cumprod(), atol=.006, err_msg=i)
        self.assertEqual([d["traded"] for d in s["decisions"]],
                         ["2026-01-19", "2026-02-02", "2026-03-02", "2026-04-01", "2026-05-01", "2026-06-01"])
        self.assertEqual(s["decisions"][-1]["decided"], "2026-05-28")

    def test_daily_runs_equal_one_catch_up_run(self):
        s = m.new_state(REG)
        for d in pd.date_range("2026-01-17", "2026-03-10"):
            old = s["history"]
            s = self.go(s, at(str(d.date())))
            self.assertEqual(s["history"][:len(old)], old)
        self.assertEqual(s, self.go(m.new_state(REG), at("2026-03-10")))

    def test_start_is_the_first_session_that_opens_after_the_first_run(self):
        self.assertEqual(self.go(m.new_state(REG), at("2026-01-19"))["history"], [])
        self.assertEqual(self.go(m.new_state(at("2026-01-19", 9)), at("2026-01-21"))["history"][0][0], "2026-01-19")
        self.assertEqual(self.go(m.new_state(at("2026-01-19", 18)), at("2026-01-21"))["history"][0][0], "2026-01-20")

    def test_unfinished_session_is_ignored(self):
        self.assertEqual(self.go(m.new_state(REG), at("2026-01-20", 23))["last_session"], "2026-01-19")

    def test_first_day_costs_only(self):
        s = self.go(m.new_state(REG), at("2026-01-20"))
        self.assertAlmostEqual(s["accounts"]["B-SPY"]["value"], 9_990)
        used = sum(s["decision"]["weights"].values())
        self.assertAlmostEqual(s["accounts"]["E1-BLEND"]["value"], 10_000 * (1 - used / 1000))

    def test_failures_leave_the_ledger_unchanged_and_are_shown(self):
        bad = {"gap": RAW.copy(), "jump": RAW.copy(), "column": RAW.drop(columns="GLD"), "stale": RAW.loc[:"2026-01-28"]}
        bad["gap"].loc["2026-02-04", "GLD"] = np.nan
        bad["jump"].loc["2026-02-04":, "TLT"] *= 1.4
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            self.assertEqual(m.run(root, lambda: RAW, REG), 0)
            self.assertEqual(m.run(root, lambda: RAW, at("2026-01-30")), 0)
            before = (root / "etf/state.json").read_text(), (root / "etf/history.csv").read_text()
            for name, raw in bad.items():
                self.assertEqual(m.run(root, lambda: raw, at("2026-02-10")), 2, name)
                self.assertEqual(((root / "etf/state.json").read_text(), (root / "etf/history.csv").read_text()), before, name)
                self.assertTrue(json.loads((root / "etf/summary.json").read_text(encoding="utf-8"))["error"], name)
            self.assertEqual(m.run(root, lambda: RAW, at("2026-02-10")), 0)
            out = json.loads((root / "etf/summary.json").read_text(encoding="utf-8"))
            self.assertIsNone(out["error"])
            self.assertEqual((out["last_session"], out["decisions"]), ("2026-02-09", 2))

    def test_changed_rules_stop_the_record(self):
        s = self.go(m.new_state(REG), at("2026-01-22"))
        with self.assertRaises(m.Stop):
            self.go({**s, "rules_digest": "x"}, at("2026-01-23"))

    def test_untraded_decision_is_announced(self):
        now = at("2026-01-31")  # Friday 30 January is the last session of the month
        p, a, c = m.prepare(RAW, now)
        s = m.advance(m.new_state(REG), p, a, c, now)
        self.assertEqual(m.summary(s, now, None, p, a)["upcoming"]["decided"], "2026-01-30")
        s2 = self.go(s, at("2026-02-03"))
        self.assertEqual(s2["decision"]["decided"], "2026-01-30")

    def test_registered_rules(self):
        self.assertEqual(m.DIGEST, "385e3a5f23ec9d37b99aede531a4da4dfa648fd6367312aa67a8f14ab279204b")


if __name__ == "__main__":
    unittest.main()
