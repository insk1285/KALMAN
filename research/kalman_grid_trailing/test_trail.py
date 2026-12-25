import unittest

import numpy as np

import trail as m
import study as s

T0, N = 1704067200, 90 * 144
UTC = T0 + 600 * np.arange(N)


def walk(seed, vol=.004, drift=0.0):
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.normal(drift, vol, N)))
    o = np.r_[100, c[:-1]]
    return o, np.maximum(o, c) * (1 + r.random(N) * .002), np.minimum(o, c) * (1 - r.random(N) * .002), c


def legs(*levels):
    c = np.repeat(np.array(levels, float), N // len(levels) + 1)[:N]
    return c, c + .01, c - .01, c


def plain(a, H, L, C, move):
    """Candle-by-candle version of the rules, written separately from trail.window."""
    cash, qty, moves, sells, exp = 250_000.0, [0.0] * 10, 0, 0, 0.0
    for t in range(len(C)):
        exp += sum(qty) * C[t]
        for k in range(10):
            lo, hi = a * (1 - .03 * (k + 1)), a * (1 - .03 * k)
            if qty[k] and H[t] > hi:
                cash, qty[k], sells = cash + qty[k] * hi * .9995, 0.0, sells + 1
            elif not qty[k] and L[t] < lo:
                cash, qty[k] = cash - 20_010, 20_000 / lo
        if move is not None and t < len(C) - 1 and not any(qty) and C[t] >= a * (1 + move):
            a, moves = C[t], moves + 1
    return (cash + sum(qty) * C[-1] * .9995) / 250_000 - 1, exp / len(C) / 250_000, sells, moves


class Trail(unittest.TestCase):
    def one(self, move, path):
        return {k: v[0] for k, v in m.simulate(UTC, *path, np.array([T0]), move).items()}

    def test_g2_equals_the_verified_simulator(self):
        for seed in range(6):
            p = walk(seed)
            old = s.simulate(UTC, *p, np.array([T0]), np.ones((1, 90), bool), T0 // 86400)[0, 0]
            self.assertAlmostEqual(self.one(None, p)["ret"], old, places=12)

    def test_matches_a_plain_loop(self):
        moved = 0
        for seed in range(10):
            p = walk(seed, (.004, .02)[seed % 2], .00003)  # the wild paths have candles wider than a step
            for move in (.03, .06):
                r = self.one(move, p)
                ret, exp, sells, moves = plain(p[0][0], *p[1:], move)
                self.assertAlmostEqual(r["ret"], ret, places=10)
                self.assertAlmostEqual(r["exposure"], exp, places=5)
                self.assertEqual((r["sells"], r["moves"]), (sells, moves))
                moved += moves
        self.assertGreater(moved, 50)

    def test_buys_after_a_rise_where_g2_does_not(self):
        p = legs(100, 110, 106, 110)
        self.assertEqual(self.one(None, p)["sells"], 0)
        r = self.one(.03, p)
        self.assertEqual((r["sells"], r["moves"]), (1, 1))
        self.assertAlmostEqual(r["ret"] * 250_000, 20_000 / .97 * .9995 - 20_010, places=6)

    def test_threshold_and_never_down(self):
        self.assertEqual(self.one(.06, legs(100, 105))["moves"], 0)
        self.assertEqual(self.one(.03, legs(100, 90, 98))["moves"], 0)

    def test_rise_then_fall_loses_more_than_g2(self):
        p = legs(100, 130, 91)
        self.assertLess(self.one(.03, p)["ret"], self.one(None, p)["ret"])


if __name__ == "__main__":
    unittest.main()
