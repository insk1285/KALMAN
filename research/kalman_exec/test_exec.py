import unittest

import numpy as np
import pandas as pd

import exec_cost as X


class Exec(unittest.TestCase):
    def test_ideal_etf_has_zero_gap_and_fee_shows_up(self):
        rng = np.random.default_rng(0)
        idx = pd.bdate_range("2015-01-01", periods=1500)
        u = pd.Series(rng.normal(0.0004, 0.01, len(idx)), index=idx)
        c = pd.Series(0.02 / 252, index=idx)
        und = 100 * (1 + u).cumprod()
        ideal = 100 * (1 + 2 * u - c).cumprod()
        s = X.gap_stats(ideal, und, c, 2)
        self.assertAlmostEqual(s["ann_gap_mean"], 0.0, places=4)
        fee = 100 * (1 + 2 * u - c - 0.01 / 252).cumprod()
        self.assertAlmostEqual(X.gap_stats(fee, und, c, 2)["ann_gap_mean"], -0.01, places=3)


if __name__ == "__main__":
    unittest.main()
