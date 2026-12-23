import sys
import unittest

import numpy as np

import compare as m
import study as s

T0, N = 1704067200, 90 * 144
UTC = T0 + 600 * np.arange(N)


def walk(seed):
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.normal(0, .004, N)))
    o = np.r_[100, c[:-1]]
    return o, np.maximum(o, c) * (1 + r.random(N) * .002), np.minimum(o, c) * (1 - r.random(N) * .002), c


def legs(*levels):
    c = np.repeat(np.array(levels, float), N // len(levels) + 1)[:N]
    return c, c + .01, c - .01, c


class Compare(unittest.TestCase):
    def one(self, name, path):
        return {k: v[0] for k, v in m.simulate(UTC, *path, np.array([T0]), m.VARIANTS[name]).items()}

    def test_g2_equals_the_verified_simulator(self):
        for seed in range(6):
            p = walk(seed)
            old = s.simulate(UTC, *p, np.array([T0]), np.ones((1, 90), bool), T0 // 86400)[0, 0]
            self.assertAlmostEqual(self.one("G2", p)["ret"], old, places=12)

    def test_no_variant_can_overspend(self):
        for n, v in m.VARIANTS.items():
            self.assertAlmostEqual(v["unit"] * len(v["lo"]), 200_000, msg=n)
            self.assertTrue((v["hi"] > v["lo"]).all())

    def test_half_in_a_rise(self):
        r = self.one("HALF", legs(100, 120))
        units = 20_000 / (100 * 1.0005)
        want = sum(units * 100 * (1 + .03 * j) * .9995 for j in range(1, 6)) - 5 * 20_010
        self.assertEqual(r["sells"], 5)
        self.assertAlmostEqual(r["ret"] * 250_000, want, places=6)
        self.assertEqual(self.one("G2", legs(100, 120))["ret"], 0)

    def test_half_rebuys_one_step_lower(self):
        r = self.one("HALF", legs(100, 103.5, 99.5, 103.5))
        self.assertEqual(r["sells"], 2)

    def test_half_in_a_fall_holds_everything(self):
        r = self.one("HALF", legs(100, 80))
        q = 5 * 20_000 / 100.05 + sum(20_000 / (100 * (1 - .03 * k)) for k in range(1, 6))
        self.assertAlmostEqual(r["ret"] * 250_000, q * 80 * .9995 - 200_100, places=6)

    def test_exposure_and_holding(self):
        r = self.one("G2", legs(100, 96))  # one step held for the second half
        self.assertAlmostEqual(r["holding"], .5, places=3)
        self.assertAlmostEqual(r["exposure"], .5 * 20_000 / 97 * 96 / 250_000, places=4)

    def test_n15_reaches_minus_30(self):
        self.assertAlmostEqual(m.VARIANTS["N15"]["lo"].min(), .7)
        self.assertAlmostEqual(m.VARIANTS["N10"]["lo"].min(), .8)


if __name__ == "__main__":
    unittest.main()
