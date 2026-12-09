import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kalman_hv"))
import ma  # noqa: E402
from test_hv import market  # noqa: E402


class Scores(unittest.TestCase):
    def test_only_matured_events_counted(self):
        idx = pd.bdate_range("2020-01-01", periods=60)
        ev = pd.DataFrame(False, index=idx, columns=["A"])
        y = pd.DataFrame(np.nan, index=idx, columns=["A"])
        for k, v in ((5, .02), (15, .04), (25, .06), (40, -.5)):
            ev.iloc[k, 0] = True
            y.iloc[k, 0] = v
        sc, N = ma.scores(ev, y)
        self.assertEqual(N.iloc[34, 0], 2)          # event at 25 matures only at 35
        self.assertTrue(np.isnan(sc.iloc[34, 0]))   # n < 3 -> no score
        self.assertEqual(N.iloc[35, 0], 3)
        self.assertEqual(N.iloc[49, 0], 3)          # event at 40 matures only at 50
        self.assertEqual(N.iloc[50, 0], 4)
        self.assertAlmostEqual(sc.iloc[35, 0], 0.04)   # single stock: pooled mean = own mean

    def test_scores_causal(self):
        f, m = market(900, 30)
        base = ma.base_mask({**f, "Volume": f["Volume"] * 100}, m)
        ev, y, _ = ma.events(f, base, 20)
        sc1, _ = ma.scores(ev, y)
        f2 = {k: v.copy() for k, v in f.items()}
        cut = f["Close"].index[700]
        for k in ("Open", "High", "Low", "Close"):
            f2[k].loc[f2[k].index > cut] *= 1.4
        ev2, y2, _ = ma.events(f2, base, 20)
        sc2, _ = ma.scores(ev2, y2)
        pd.testing.assert_frame_equal(sc1.loc[:cut], sc2.loc[:cut])


class Events(unittest.TestCase):
    def test_touch_and_hold(self):
        idx = pd.bdate_range("2021-01-01", periods=40)
        C = pd.Series(np.linspace(100, 140, 40), index=idx)
        f = {"Open": C.to_frame("A"), "Close": C.to_frame("A"), "High": (C * 1.01).to_frame("A"),
             "Low": (C * 0.998).to_frame("A"), "Volume": pd.DataFrame(1e7, index=idx, columns=["A"])}
        sma = C.rolling(5).mean()
        f["Low"].iloc[30, 0] = sma.iloc[30] * 0.999       # touch
        base = pd.DataFrame(True, index=idx, columns=["A"])
        ev, y, _ = ma.events(f, base, 5)
        self.assertTrue(ev.iloc[30, 0])
        self.assertEqual(int(ev["A"].sum()), 1)


class Tests(unittest.TestCase):
    def test_persistence_detects_planted_signal(self):
        rng = np.random.default_rng(0)
        idx = pd.bdate_range("2019-07-01", periods=600)
        cols = [f"T{j}" for j in range(50)]
        sc = pd.DataFrame(rng.normal(size=(600, 50)), index=idx, columns=cols)
        ev = pd.DataFrame(rng.random((600, 50)) < 0.05, index=idx, columns=cols)
        y = (0.01 * sc + rng.normal(0, .02, (600, 50))).where(ev)
        t = ma.persistence(ev, y, sc, ("2019-07-01", "2022-12-31"))
        self.assertGreater(t["top_minus_bottom_monthly"], 0)
        self.assertLess(t["p_top_gt_bottom"], 0.01)

    def test_simulate_causal_and_bounded(self):
        f, m = market(900, 30)
        base = ma.base_mask({**f, "Volume": f["Volume"] * 100}, m)
        ev, y, sma = ma.events(f, base, 20)
        sc, _ = ma.scores(ev, y)
        xf = f["Close"] < 0.97 * sma
        d, tr = ma.simulate(f, ev, -sc, xf, 10, "2018-06-01", "2020-06-30")
        self.assertLessEqual(d["expo"].max(), 1.0 + 1e-12)
        self.assertGreater(len(tr), 10)
        self.assertLessEqual(tr["held"].max(), ma.H)
        cut = f["Close"].index[600]
        f2 = {k: v.copy() for k, v in f.items()}
        for k in ("Open", "High", "Low", "Close"):
            f2[k].loc[f2[k].index > cut] *= 1.3
        ev2, y2, sma2 = ma.events(f2, base, 20)
        sc2, _ = ma.scores(ev2, y2)
        d2, _ = ma.simulate(f2, ev2, -sc2, f2["Close"] < 0.97 * sma2, 10, "2018-06-01", "2020-06-30")
        pd.testing.assert_series_equal(d["ret"].loc[:cut], d2["ret"].loc[:cut])


if __name__ == "__main__":
    unittest.main()
