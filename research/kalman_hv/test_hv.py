import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hv  # noqa: E402


def market(n=900, k=40, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2017-01-02", periods=n)
    cols = [f"T{j}" for j in range(k)]
    sig = np.linspace(0.01, 0.04, k)
    lr = rng.normal(0.0004, 1, (n, k)) * sig
    C = pd.DataFrame(50 * np.exp(lr.cumsum(0)), index=idx, columns=cols)
    O = C.shift(1) * np.exp(rng.normal(0, .3, (n, k)) * sig)
    O.iloc[0] = C.iloc[0]
    H = np.maximum(O, C) * (1 + np.abs(rng.normal(0, .5, (n, k))) * sig)
    L = np.minimum(O, C) * (1 - np.abs(rng.normal(0, .5, (n, k))) * sig)
    V = pd.DataFrame(1e6, index=idx, columns=cols)
    f = {"Open": O, "High": H, "Low": L, "Close": C, "Volume": V}
    member = pd.DataFrame(True, index=idx, columns=cols)
    return f, member


class Features(unittest.TestCase):
    def test_rsi_bounds_and_extremes(self):
        C = pd.DataFrame({"a": [1, 2, 3, 4, 5, 4, 3, 2, 1.0]})
        r = hv.rsi(C, 2)["a"]
        self.assertTrue(((r.dropna() >= 0) & (r.dropna() <= 100)).all())
        self.assertGreater(r.iloc[4], 90)
        self.assertLess(r.iloc[-1], 10)

    def test_hv_is_top_quintile(self):
        f, m = market()
        F = hv.features(f, m)
        d = f["Close"].index[-1]
        names = F["hv"].loc[d]
        self.assertEqual(int(names.sum()), 8)                  # top 20% of 40
        self.assertTrue(all(int(c[1:]) >= 28 for c in names[names].index))   # highest-sigma names


class Simulation(unittest.TestCase):
    def setUp(self):
        self.f, self.m = market()
        self.F = hv.features(self.f, self.m)
        self.F["_C"] = self.f["Close"]
        self.per = ("2018-03-01", "2020-06-30")

    def test_no_lookahead(self):
        cut = self.f["Close"].index[650]
        for s in hv.STRATS:
            d1, t1 = hv.simulate(self.f, self.F, s, 10, *self.per)
            f2 = {k: v.copy() for k, v in self.f.items()}
            for k in ("Open", "High", "Low", "Close"):
                f2[k].loc[f2[k].index > cut] *= 1.5
            F2 = hv.features(f2, self.m); F2["_C"] = f2["Close"]
            d2, t2 = hv.simulate(f2, F2, s, 10, *self.per)
            pd.testing.assert_series_equal(d1["ret"].loc[:cut], d2["ret"].loc[:cut], obj=s)

    def test_slots_and_holds(self):
        for s in hv.STRATS:
            d, tr = hv.simulate(self.f, self.F, s, 10, *self.per)
            self.assertLessEqual(d["expo"].max(), hv.SLOTS * hv.W + 1e-12)
            self.assertGreater(len(tr), 10, s)
            if s in hv.MAX_HOLD:
                self.assertLessEqual(tr["held"].max(), hv.MAX_HOLD[s])
            else:
                self.assertTrue((tr["held"] == 1).all())

    def test_costs_reduce_returns(self):
        d10, tr = hv.simulate(self.f, self.F, "S1_rsi2", 10, *self.per)
        d25, _ = hv.simulate(self.f, self.F, "S1_rsi2", 25, *self.per)
        diff = (d10["ret"] - d25["ret"]).sum()
        self.assertAlmostEqual(diff, 2 * len(tr) * hv.W * 15e-4, delta=hv.W * 15e-4 * 12)

    def test_breakout_fills_only_on_trigger(self):
        d, tr = hv.simulate(self.f, self.F, "S3_breakout", 0, *self.per)
        O, H, R = self.f["Open"], self.f["High"], self.F["range"]
        for _, t in tr.head(30).iterrows():
            e = t["entry"]; prev = O.index[O.index.get_loc(e) - 1]
            self.assertGreaterEqual(H.at[e, t["ticker"]], O.at[e, t["ticker"]] + 0.5 * R.at[prev, t["ticker"]] - 1e-9)

    def test_placebo_null(self):
        d, tr = hv.simulate(self.f, self.F, "S1_rsi2", 10, *self.per)
        p, _ = hv.placebo_p(self.f, self.F, tr, "S1_rsi2", draws=300)
        self.assertGreater(p, 0.01)          # random-walk data: no edge expected


if __name__ == "__main__":
    unittest.main()
