import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import study as s

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kalman_forward"))
import grid_paper as gp  # noqa: E402


def path(n, seed, sd=.004):
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.normal(0, sd, n)))
    o = np.r_[100, c[:-1]]
    return o, np.maximum(o, c) * (1 + r.random(n) * .002), np.minimum(o, c) * (1 - r.random(n) * .002), c


T0 = int(datetime(2024, 1, 1, tzinfo=timezone.utc).timestamp())  # a Monday
N = 90 * 144


class Study(unittest.TestCase):
    def test_streak_and_phase(self):
        ix = pd.date_range("2020-01-01", periods=1000)
        t = pd.Series(1.0, index=ix)
        for i, v in [(10, 1.25), (50, 1.5), (90, 1.75), (130, 2.0), (400, 1.75)]:
            t.iloc[i:] = v
        c = s.rate_cycle(t)
        self.assertEqual(list(c["streak"].iloc[[9, 10, 50, 130, 400]]), [0, 1, 2, 4, 1])
        self.assertEqual(list(c["phase"].iloc[[9, 90, 130, 310, 311, 400, 581]]),
                         ["HOLD", "HIKE_EARLY", "HIKE_LATE", "HIKE_LATE", "HOLD", "CUT_EARLY", "HOLD"])
        self.assertAlmostEqual(c["cum"].iloc[130], 1.0)

    def test_target_range_switch(self):
        old = pd.Series([1.0, 1.0], index=pd.to_datetime(["2008-12-14", "2008-12-15"]))
        up = pd.Series([.25, .25], index=pd.to_datetime(["2008-12-16", "2008-12-17"]))
        t, m = s.target_series(old, up)
        self.assertEqual(list(t), [1, 1, .25, .25])
        self.assertEqual(list(m), [1, 1, .125, .125])

    def test_regime_is_causal(self):
        c = pd.Series(path(1200, 3, .03)[3], index=pd.date_range("2018-01-01", periods=1200))
        full, cut = s.market_regime(c), s.market_regime(c.iloc[:900])
        pd.testing.assert_frame_equal(full.iloc[:900], cut)
        self.assertGreater(full["cell"].nunique(), 3)

    def test_lag_never_uses_same_day(self):
        x = pd.Series([1., 2., 3.], index=pd.to_datetime(["2024-01-05", "2024-01-08", "2024-01-09"]))
        out = s.daily_lag(x, pd.date_range("2024-01-06", "2024-01-10"))
        self.assertEqual(list(out), [1, 1, 1, 2, 3])

    def test_grid_matches_live_engine(self):
        """The fast simulator reproduces grid_paper.run (tick rounding off) to the won."""
        for seed in (1, 2, 5):
            o, h, l, c = path(N, seed)
            utc = T0 + 600 * np.arange(N)
            got = s.simulate(utc, o, h, l, c, np.array([T0]), np.ones((1, 90), bool), T0 // 86400)[0, 0]
            now = datetime.fromtimestamp(T0, timezone.utc)
            rules = {**gp.RULES, "coins": ["BTC"], "cash": 250_000}
            lv = [{"k": k, "buy": o[0] * (1 - .03 * k), "sell": o[0] * (1 - .03 * (k - 1)), "state": "buy", "since_utc": gp.iso(now),
                   "qty": 0.0, "cost_krw": 0.0, "round_trips": 0} for k in range(1, 11)]
            st = {"rules_digest": gp.digest(rules), "next_id": 1, "cash": 250_000.0, "realized": 0.0, "fees": 0.0, "buys": 0, "sells": 0,
                  "rejected": 0, "last_run_utc": None, "coins": {"BTC": {"anchor": o[0], "tick": 0, "cursor_utc": gp.iso(now), "levels": lv}}}
            cs = [{"t": now + timedelta(minutes=10 * i), "low": l[i], "high": h[i]} for i in range(N)]
            gp.run(st, {"BTC": cs}, now + timedelta(days=90), rules)
            eq = st["cash"] + sum(x["qty"] for x in lv if x["state"] == "sell") * c[-1] * (1 - s.FEE)
            self.assertGreater(st["buys"], 5)
            self.assertAlmostEqual(got * 250_000 + 250_000, eq, places=4)

    def test_pause_blocks_buys_and_resumes_at_open(self):
        utc = T0 + 600 * np.arange(N)
        o = np.full(N, 100.0)
        o[144:] = 90.5
        h, l, c = o + .01, o - .01, o.copy()
        g = np.ones((3, 90), bool)
        g[1] = False
        g[2, 1:3] = False
        r = s.simulate(utc, o, h, l, c, np.array([T0]), g, T0 // 86400)[:, 0]
        self.assertEqual(r[1], 0)
        self.assertLess(r[0], 0)  # bought at 97, 94, 91
        self.assertAlmostEqual(r[2] * 250_000, -3 * 20_000 * (.0005 + .0005), places=6)  # bought at the open, 90.5

    def test_overlapping_starts_are_independent(self):
        n = 100 * 144
        o, h, l, c = path(n, 9)
        utc = T0 + 600 * np.arange(n)
        g = np.ones((1, 101), bool)
        both = s.simulate(utc, o, h, l, c, T0 + 86400 * np.array([0, 7]), g, T0 // 86400)[0]
        one = s.simulate(utc[7 * 144:], *(x[7 * 144:] for x in (o, h, l, c)), np.array([T0 + 7 * 86400]), g, T0 // 86400)[0]
        self.assertTrue(np.isfinite(both).all())
        self.assertAlmostEqual(both[1], one[0], places=12)

    def test_shift_p_finds_signal_only_when_present(self):
        r = np.random.default_rng(1)
        lab = np.repeat(r.integers(0, 2, 40), 10)
        y = r.normal(0, 1, 400)
        self.assertLess(s.shift_p(lab, y + 2 * lab, s.mean_gap(1), 26, 1)[1], .02)
        self.assertGreater(s.shift_p(lab, y, s.mean_gap(1), 26, 1)[1], .02)


if __name__ == "__main__":
    unittest.main()
