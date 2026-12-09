import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import target as T  # noqa: E402


def series(n=1500, vol=0.09, seed=0):
    idx = pd.bdate_range("2005-01-03", periods=n)
    r = pd.Series(np.random.default_rng(seed).normal(0.0004, vol / np.sqrt(252), n), index=idx)
    return r, pd.Series(0.0001, index=idx)


class Lev(unittest.TestCase):
    def test_leverage_hits_target_and_cap(self):
        r, cash = series()
        lev = T.leverage_path(r, 0.18)
        self.assertAlmostEqual(float(lev.dropna().median()), 2.0, delta=0.3)
        self.assertLessEqual(float(lev.max()), T.LMAX)
        x = T.levered(r, cash, lev).dropna()
        self.assertAlmostEqual(float(x.std() * np.sqrt(252)), 0.18, delta=0.03)

    def test_leverage_is_causal(self):
        r, cash = series()
        cut = r.index[900]
        r2 = r.copy(); r2.loc[r.index > cut] *= 5
        a, b = T.leverage_path(r, 0.15), T.leverage_path(r2, 0.15)
        pd.testing.assert_series_equal(a.loc[:cut], b.loc[:cut])

    def test_constant_within_month_and_financing(self):
        r, cash = series()
        lev = T.leverage_path(r, 0.2).dropna()
        per_month = lev.groupby(lev.index.to_period("M")).nunique()
        self.assertTrue((per_month <= 2).all())    # month-end day carries the old value, then new one
        x = T.levered(pd.Series(0.0, index=r.index), cash, pd.Series(2.0, index=r.index))
        self.assertAlmostEqual(float(x.iloc[5]), -(0.0001 + T.SPREAD / 252))


if __name__ == "__main__":
    unittest.main()
