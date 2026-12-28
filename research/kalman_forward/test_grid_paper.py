"""Offline tests for grid_paper.py (no network)."""
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import grid_paper as gp

T0 = datetime(2026, 12, 14, 9, 3, tzinfo=timezone.utc)
M = timedelta(minutes=10)


def book(mid, tick=1.0):
    return {"orderbook_units": [dict(bid_price=mid - tick / 2 - i * tick, bid_size=1e6, ask_price=mid + tick / 2 + i * tick, ask_size=1e6) for i in range(15)]}


BOOKS = {c: book(1000.0) for c in gp.RULES["coins"]}


def candle(i, low, high):
    return {"t": gp.ceil10(T0) + i * M, "low": low, "high": high}


class GridPaperTest(unittest.TestCase):
    def setUp(self):
        self.st = gp.new_state(T0, BOOKS)
        self.xrp = self.st["coins"]["XRP"]

    def test_ladder(self):
        lv = self.xrp["levels"]
        self.assertEqual(len(lv), 10)
        self.assertEqual([x["buy"] for x in lv[:3]], [970.0, 940.0, 910.0])
        self.assertEqual([x["sell"] for x in lv[:3]], [1000.0, 970.0, 940.0])
        self.assertEqual(lv[-1]["buy"], 700.0)

    def test_touch_is_not_a_fill_and_strict_through_is(self):
        orders = gp.run(self.st, {"XRP": [candle(0, 970.0, 1001.0)]}, T0 + 2 * M)
        self.assertEqual(orders, [])
        orders = gp.run(self.st, {"XRP": [candle(1, 945.0, 990.0)]}, T0 + 3 * M)
        self.assertEqual([(o["side"], o["level"]) for o in orders], [("BUY", 1)])  # 940 not reached
        self.assertAlmostEqual(self.st["cash"], 1_000_000 - 20_000 * 1.0005)

    def test_round_trip_and_rebuy(self):
        cs = [candle(0, 945.0, 990.0),    # buy step 1 (970)
              candle(1, 960.0, 1005.0),   # sell step 1 at 1000 (placed at candle 0 close)
              candle(2, 965.0, 990.0)]    # buy step 1 again
        orders = gp.run(self.st, {"XRP": cs}, T0 + 5 * M)
        self.assertEqual([o["reason"] for o in orders], ["grid_buy", "grid_sell", "grid_buy"])
        sell = orders[1]
        self.assertEqual(sell["price"], 1000.0)
        exp = 20_000 / 970 * 1000 * (1 - 0.0005) - 20_000 * 1.0005
        self.assertAlmostEqual(sell["pnl_krw"], round(exp, 2))
        self.assertEqual(self.xrp["levels"][0]["round_trips"], 1)

    def test_same_candle_cannot_buy_and_sell(self):
        orders = gp.run(self.st, {"XRP": [candle(0, 960.0, 1010.0)]}, T0 + 2 * M)
        self.assertEqual([o["reason"] for o in orders], ["grid_buy"])

    def test_cursor_skips_processed_candles(self):
        cs = [candle(0, 935.0, 990.0)]
        gp.run(self.st, {"XRP": cs}, T0 + 2 * M)
        orders = gp.run(self.st, {"XRP": cs}, T0 + 3 * M)
        self.assertEqual(orders, [])

    def test_deep_drop_fills_all_and_cash_limit(self):
        st = gp.new_state(T0, BOOKS)
        st["cash"] = 50_000
        orders = gp.run(st, {"BTC": [candle(0, 600.0, 1000.0)]}, T0 + 2 * M)
        self.assertEqual(sum(o["reason"] == "grid_buy" for o in orders), 2)
        self.assertEqual(sum(o["reason"] == "rejected_cash" for o in orders), 8)

    def test_g2_rules_are_unchanged(self):
        # digest already stored in the live G2 paper state; it must never move
        self.assertEqual(gp.DIGEST, "374b75b143a87d264be66ed1fe8f442dd572aa4ce2782fefe0acd665b695a95d")

    def test_g3_is_a_separate_wide_account(self):
        g3 = gp.RULES_G3
        books = {c: book(1000.0) for c in g3["coins"]}
        st = gp.new_state(T0, books, g3)
        self.assertEqual(len(st["coins"]), 17)
        crash = {c: [candle(0, 600.0, 1000.0)] for c in g3["coins"]}
        orders = gp.run(st, crash, T0 + 2 * M, g3)
        self.assertEqual([o["reason"] for o in orders], ["grid_buy"] * 170)  # cash covers every step
        self.assertAlmostEqual(st["cash"], 1_200_000 - 170 * 6_000 * 1.0005)
        self.assertEqual((orders[0]["order_id"], orders[0]["account"], orders[0]["krw"]), ("G3-000001", "G3-WIDE", 6_000))
        with self.assertRaises(SystemExit):
            gp.run(st, {}, T0)  # G3 state under G2 rules

    def test_equity_row_per_run(self):
        gp.run(self.st, {"XRP": [candle(0, 935.0, 990.0)]}, T0 + 2 * M)
        s = gp.summarize(self.st, BOOKS, [], 1)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "equity.csv"
            gp.append_equity(p, s)
            gp.append_equity(p, s)
            lines = p.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0], "time_utc,equity_krw,held_steps")
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[1], f"{s['last_run_utc']},{s['account']['equity_krw']},2")

    def test_digest_guard(self):
        self.st["rules_digest"] = "x"
        with self.assertRaises(SystemExit):
            gp.run(self.st, {}, T0)


if __name__ == "__main__":
    unittest.main()
