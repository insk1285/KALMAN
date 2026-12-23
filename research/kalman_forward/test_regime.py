import unittest
from datetime import date, datetime, timedelta, timezone

import regime as g

T = date(2026, 12, 23)
D = timedelta(days=1)


def closes(f, end=T, n=400):
    return {end - D * i: float(f(n - i)) for i in range(1, n + 1)}


def target():
    out, d = {}, date(2025, 1, 1)
    while d < T:
        out[d] = 4.5 if d < date(2025, 9, 18) else 3.75 if d < date(2026, 9, 17) else 4.0 if d < date(2026, 12, 10) else 4.25
        d += D
    return out


def y2(v=4.86):
    return {T - D * i: v for i in range(1, 200)}


class Regime(unittest.TestCase):
    def test_trend(self):
        self.assertEqual(g.trend_row(T, closes(lambda i: 100 + i))["trend"], "UP")
        self.assertEqual(g.trend_row(T, closes(lambda i: 1000 - i))["trend"], "DOWN")
        c = closes(lambda i: 100 + i)
        c[T - D] = 50.0
        self.assertEqual(g.trend_row(T, c)["trend"], "SIDE")

    def test_same_day_values_are_never_used(self):
        c = closes(lambda i: 100 + i)
        self.assertEqual(g.trend_row(T, c), g.trend_row(T, {**c, T: 1.0}))
        a = g.rate_row(T, target(), y2())
        self.assertEqual(a, g.rate_row(T, {**target(), T: 9.0}, {**y2(), T: 9.0}))

    def test_missing_close_is_an_error(self):
        c = closes(lambda i: 100 + i)
        del c[T - D * 5]
        with self.assertRaises(ValueError):
            g.trend_row(T, c)

    def test_streak(self):
        r = g.rate_row(T, target(), y2())
        self.assertEqual((r["rate_dir"], r["rate_streak"], r["days_since_first"], r["days_since_last"], r["rate_cum"], r["holding"]),
                         (1, 2, 97, 13, .5, 0))
        self.assertAlmostEqual(r["gap"], 4.86 - 4.125)
        self.assertAlmostEqual(r["gap_chg63"], -.25)
        self.assertEqual(g.rate_row(date(2026, 9, 1), target(), {date(2026, 9, 1) - D * i: 4. for i in range(1, 90)})["holding"], 1)

    def test_stale_rates_are_refused(self):
        with self.assertRaises(ValueError):
            g.rate_row(T, target(), {d - D * 10: v for d, v in y2().items()})

    def test_backfill_then_past_rows_stay(self):
        c = closes(lambda i: 100 + i)
        rows, err = g.update([], T, c, None, None)
        self.assertEqual((len(rows), rows[0]["day"], rows[-1]["rate_dir"], err), (10, "2026-12-14", "", None))
        rows, _ = g.update(rows, T, c, target(), y2())
        self.assertTrue(all(r["rate_dir"] == 1 for r in rows))
        before = [dict(r) for r in rows]
        again, _ = g.update(rows, T, closes(lambda i: 1000 - i), {k: v + 1 for k, v in target().items()}, y2(1.0))
        self.assertEqual(before, again)

    def test_summary(self):
        rows, _ = g.update([], T, closes(lambda i: 100 + i), None, None)
        s = g.summarize(rows, datetime(2026, 12, 23, tzinfo=timezone.utc), "rates: TimeoutError")
        self.assertEqual((s["trend_days"], s["counts"]["UP"], s["today"]["gap"], s["error"]), (10, 10, None, "rates: TimeoutError"))

    def test_treasury_csv(self):
        t = 'Date,"1 Mo","2 Yr"\n12/22/2026,4.34,4.85\n12/21/2026,4.31,\n'
        self.assertEqual(g.parse_treasury(t), {date(2026, 12, 22): 4.85})


if __name__ == "__main__":
    unittest.main()
