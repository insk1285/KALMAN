import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fund as F  # noqa: E402


def vint(rows):
    """rows: (date, value, realtime_start, realtime_end)"""
    df = pd.DataFrame(rows, columns=["date", "value", "realtime_start", "realtime_end"])
    for c in ("date", "realtime_start", "realtime_end"):
        df[c] = pd.to_datetime(df[c])
    return df


def quarterly(levels, start="2000-01-01", pub_lag=30, revised=None):
    q = pd.date_range(start, periods=len(levels), freq="QS")
    rows = []
    for i, (d, v) in enumerate(zip(q, levels)):
        pub = d + pd.offsets.QuarterEnd(0) + pd.Timedelta(days=pub_lag)
        if revised and i in revised:
            rv_date, rv_val = revised[i]
            rows.append((d, v, pub, pd.Timestamp(rv_date) - pd.Timedelta(days=1)))
            rows.append((d, rv_val, rv_date, "2262-04-11"))
        else:
            rows.append((d, v, pub, "2262-04-11"))
    return vint(rows)


class Fund(unittest.TestCase):
    def test_release_lag_respected(self):
        v = quarterly([100, 101, 102, 103, 104, 110])
        # Q2-2001 (index 5) ends 2001-06-30, public 2001-07-30
        g, q = F.yoy_at(v, pd.Timestamp("2001-07-15"))
        self.assertEqual(q, pd.Timestamp("2001-01-01"))
        self.assertAlmostEqual(g, 0.04)
        g2, q2 = F.yoy_at(v, pd.Timestamp("2001-08-01"))
        self.assertEqual(q2, pd.Timestamp("2001-04-01"))
        self.assertAlmostEqual(g2, 110 / 101 - 1)

    def test_revision_not_seen_before_its_vintage(self):
        v = quarterly([100, 101, 102, 103, 104], revised={4: ("2002-01-01", 90)})
        g_before, _ = F.yoy_at(v, pd.Timestamp("2001-12-01"))
        g_after, _ = F.yoy_at(v, pd.Timestamp("2002-02-01"))
        self.assertAlmostEqual(g_before, 0.04)
        self.assertAlmostEqual(g_after, -0.10)

    def test_restored_value_overlap_uses_latest_vintage(self):
        rows = [("2000-01-01", 100, "2000-02-01", "2262-04-11"),      # A, merged A..A interval
                ("2000-01-01", 90, "2000-06-01", "2000-08-31")]       # interim B
        v = vint(rows)
        self.assertEqual(F.snapshot(v, pd.Timestamp("2000-07-01")).iloc[0], 90)
        self.assertEqual(F.snapshot(v, pd.Timestamp("2000-10-01")).iloc[0], 100)

    def test_rate_flag_and_vote(self):
        idx = pd.bdate_range("2000-01-03", periods=300)
        val = pd.Series(np.linspace(4, 5, 300), index=idx)
        pub = pd.Series(idx + pd.Timedelta(days=1), index=idx)
        chg = F.rate_change_at((val, pub), idx[-1] + pd.Timedelta(days=1))
        self.assertAlmostEqual(chg, 126 / 299, places=6)
        self.assertIsNone(F.rate_change_at((val, pub), idx[50]))
        t = pd.DataFrame({"G": [True, False, None], "E": [True, False, True], "R": [False, False, None]},
                         index=pd.to_datetime(["2005-01-31", "2005-02-28", "2005-03-31"]))
        fv = F.fund_vote(None, t)
        self.assertEqual(list(fv["SPY"].round(4)), [round(2 / 3, 4), 0.0, 1.0])

    def test_overlay_caps_next_session_only(self):
        idx = pd.bdate_range("2005-01-03", "2005-04-29")
        lev = pd.Series(2.0, index=idx)
        me = [d for d in idx if (d + pd.offsets.BDay(1)).month != d.month]
        t = pd.DataFrame({"G": [False, True, True], "E": [False, True, True], "R": [True, True, True]}, index=me[:3])
        out = F.overlay_leverage(lev, F.vote_share(t))
        self.assertEqual(out.loc[me[0]], 2.0)                      # decided at close, effective next session
        self.assertEqual(out.loc[me[0] + pd.offsets.BDay(1)], 1.0)
        self.assertEqual(out.loc[me[1] + pd.offsets.BDay(1)], 2.0)

    def test_learned_share_uses_only_finished_outcomes(self):
        idx = pd.bdate_range("2003-01-01", "2012-12-31")
        rng = np.random.default_rng(3)
        prices = pd.DataFrame({"SPY": 100 * np.exp(rng.normal(3e-4, .01, len(idx)).cumsum()),
                               "IEF": 100 * np.exp(rng.normal(1e-4, .004, len(idx)).cumsum())}, index=idx)
        me = pd.DatetimeIndex([d for d in idx if (d + pd.offsets.BDay(1)).month != d.month])
        t = pd.DataFrame({k: rng.random(len(me)) > .4 for k in F.SIG8}, index=me).astype(object)
        prices.loc[:"2003-06-30", "IEF"] = np.nan          # IEF history starts later, as in real data
        t.iloc[5, 0] = float("nan")                        # missing flag must not count as "on"
        s1, w1 = F.learned_share(prices, t)
        self.assertFalse(s1.isna().any())
        self.assertTrue(all(np.isfinite(list(w.values())).all() for w in w1.values()))
        d = me[60]
        p2 = prices.copy(); m = p2.index > d
        p2.loc[m, "SPY"] *= np.exp(np.linspace(0, 2, m.sum()))
        s2, w2 = F.learned_share(p2, t)
        self.assertAlmostEqual(s1[d], s2[d], places=12)
        self.assertNotEqual(w1[me[-1]], w2[me[-1]])          # later decisions do learn from the change
        self.assertTrue(((s1 >= 0) & (s1 <= 1)).all())
        self.assertGreater(len(w1), len(me) - F.MIN_TRAIN - 10)


if __name__ == "__main__":
    unittest.main()
