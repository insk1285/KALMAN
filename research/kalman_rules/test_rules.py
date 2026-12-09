import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kalman_hv"))
import rules as R  # noqa: E402
from test_hv import market  # noqa: E402


def setup(n=1200, k=20):
    f, m = market(n, k)
    f["eligible"] = m
    cash = pd.Series(0.0001, index=f["Close"].index)
    prio = pd.DataFrame(0.0, index=f["Close"].index, columns=f["Close"].columns)
    return f, cash, prio


class Signals(unittest.TestCase):
    def test_cross_up_is_event(self):
        a = pd.DataFrame({"x": [1, 2, 3, 2, 4.0]})
        b = pd.DataFrame({"x": [2, 2, 2, 2.5, 2.5]})
        self.assertEqual(R.cross_up(a, b)["x"].tolist(), [False, False, True, False, True])

    def test_all_entries_and_exits_run(self):
        f, cash, prio = setup()
        I = R.indicators(f)
        for e in R.ENTRIES:
            c = R.entry_signal(I, e) & f["eligible"]
            self.assertGreater(int(c.to_numpy().sum()), 0, e)
        for x in R.EXITS:
            d, tr = R.simulate(f, I, R.entry_signal(I, "x50"), prio, x, cash, 5, 0.2)
            self.assertGreater(len(tr), 5, x)
            self.assertLessEqual(tr["held"].max(), R.MAXHOLD)
            self.assertLessEqual(d["expo"].max(), 1.0 + 1e-12)
            if x == "hold5":
                self.assertTrue((tr["held"] == 5).all() or (tr["held"] <= 5).all())


class Causality(unittest.TestCase):
    def test_future_does_not_change_past(self):
        f, cash, prio = setup()
        cut = f["Close"].index[900]
        I = R.indicators(f)
        f2 = {k: v.copy() for k, v in f.items()}
        for k in ("Open", "High", "Low", "Close"):
            f2[k].loc[f2[k].index > cut] *= 1.3
        I2 = R.indicators(f2)
        for e, x in (("rsi2_10", "trail"), ("g20_100", "tp_sl"), ("brk20", "below50")):
            d1, _ = R.simulate(f, I, R.entry_signal(I, e), prio, x, cash, 5, 0.2)
            d2, _ = R.simulate(f2, I2, R.entry_signal(I2, e), prio, x, cash, 5, 0.2)
            pd.testing.assert_series_equal(d1["gross"].loc[:cut], d2["gross"].loc[:cut])


class Stats(unittest.TestCase):
    def test_reality_check_null_and_signal(self):
        rng = np.random.default_rng(1)
        D = rng.normal(0, 0.01, (1500, 10))
        self.assertGreater(R.reality_check(D, draws=200), 0.05)
        D[:, 3] += 0.002
        self.assertLess(R.reality_check(D, draws=200), 0.05)

    def test_tp_sl_levels(self):
        f, cash, prio = setup()
        I = R.indicators(f)
        d, tr = R.simulate(f, I, R.entry_signal(I, "x50"), prio, "tp_sl", cash, 5, 0.2)
        C = f["Close"]
        for _, t in tr.head(40).iterrows():
            if t["held"] >= R.MAXHOLD:
                continue
            ex_day = C.index[C.index.get_loc(t["exit"]) - 1]
            e_open = f["Open"].at[t["entry"], t["ticker"]]
            r = C.at[ex_day, t["ticker"]] / e_open
            self.assertTrue(r >= 1.10 - 1e-9 or r <= 0.95 + 1e-9)


if __name__ == "__main__":
    unittest.main()
