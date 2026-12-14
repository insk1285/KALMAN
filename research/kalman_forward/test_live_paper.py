"""Offline tests for live_paper.py (fake market, no network)."""
import math
import unittest
from datetime import datetime, timedelta, timezone

import live_paper as lp

T0 = datetime(2026, 12, 14, 9, 5, tzinfo=timezone.utc)


def book(mid, tick=1.0, size=1000.0):
    units = [dict(bid_price=mid - tick / 2 - i * tick, bid_size=size, ask_price=mid + tick / 2 + i * tick, ask_size=size) for i in range(15)]
    return {"orderbook_units": units}


class FakeMarket:
    def __init__(self, now, r24, prices, highs=None, flags=None):
        self.now = now
        hour = now.replace(minute=0, second=0)
        self.hourly = {}
        for c in lp.COINS:
            last = prices.get(c, 1000.0)
            first = last / math.exp(r24.get(c, 0.0))
            self.hourly[c] = [(hour - timedelta(hours=25 - i), first if i < 24 else last) for i in range(25)]
        self.books = {c: book(prices.get(c, 1000.0)) for c in lp.COINS}
        self.flags = flags or {}
        self.highs = highs or {}

    def minutes10(self, coin, since):
        return [(t, h) for t, h in self.highs.get(coin, []) if t >= since and t + timedelta(minutes=10) <= self.now]


class LivePaperTest(unittest.TestCase):
    def test_walks(self):
        asks = [(100.0, 1.0), (101.0, 10.0)]
        px, qty = lp.buy_walk(asks, 201.0)
        self.assertAlmostEqual(qty, 2.0)
        self.assertAlmostEqual(px, 100.5)
        self.assertIsNone(lp.buy_walk(asks, 10_000))
        self.assertAlmostEqual(lp.sell_walk([(99.0, 1.0), (98.0, 5.0)], 2.0), 98.5)
        self.assertEqual(lp.ceil_tick(108.01, 1.0), 109.0)

    def test_trigger_buy_take_profit_and_time_exit(self):
        st = lp.new_state(T0)
        m = FakeMarket(T0, {"SOL": math.log(0.90)}, {"SOL": 1000.0})
        orders, log = lp.run(st, m, T0)
        sig = {s["coin"]: s["status"] for s in log["signals"]}
        self.assertEqual(sig["SOL"], "trigger")
        buys = [o for o in orders if o["side"] == "BUY"]
        self.assertEqual(len(buys), 2)  # one per account
        t8 = st["accounts"]["G1-T8"]
        self.assertAlmostEqual(t8["cash"], 1_000_000 - 20_000 * 1.0005)
        lot = t8["lots"][0]
        self.assertEqual(lot["target"], lp.ceil_tick(lot["price"] * 1.08, 1.0))

        # price falls 3%: one grid add; a 10-min candle touching (not exceeding) the target does not fill
        t1 = T0 + timedelta(minutes=30)
        m = FakeMarket(t1, {"SOL": math.log(0.88)}, {"SOL": 970.0}, highs={"SOL": [(T0 + timedelta(minutes=10), lot["target"])]})
        orders, _ = lp.run(st, m, t1)
        self.assertEqual([o["reason"] for o in orders if o["account"] == "G1-T8"], ["grid_add"])
        self.assertEqual(st["episodes"]["SOL"]["units"], 2)

        # a later candle trades above both targets -> both T8 lots fill at their own limit price
        t2 = T0 + timedelta(hours=5)
        add = st["accounts"]["G1-T8"]["lots"][1]
        m = FakeMarket(t2, {}, {"SOL": 1000.0}, highs={"SOL": [(T0 + timedelta(hours=4), lot["target"] + 1)]})
        orders, _ = lp.run(st, m, t2)
        tp = [o for o in orders if o["reason"] == "take_profit"]
        self.assertEqual([o["price"] for o in tp], [lot["target"], add["target"]])
        self.assertTrue(all(o["pnl_krw"] > 0 for o in tp))
        self.assertEqual(st["accounts"]["G1-H72"]["sells"], 0)

        # after 72h the H72 lots are sold at market
        t3 = T0 + timedelta(hours=73)
        m = FakeMarket(t3, {}, {"SOL": 990.0})
        orders, _ = lp.run(st, m, t3)
        self.assertEqual([o["account"] for o in orders if o["reason"] == "time_exit"], ["G1-H72", "G1-H72"])
        for a in st["accounts"].values():
            self.assertEqual(a["lots"], [])
        self.assertNotIn("SOL", st["episodes"])

    def test_market_crash_and_flags_do_not_trigger(self):
        st = lp.new_state(T0)
        allc = {c: math.log(0.90) for c in lp.COINS}
        _, log = lp.run(st, FakeMarket(T0, allc, {}), T0)
        self.assertTrue(all(s["status"] == "market_not_calm" for s in log["signals"]))
        _, log = lp.run(st, FakeMarket(T0, {"ADA": math.log(0.70)}, {}), T0)
        self.assertEqual({s["coin"]: s["status"] for s in log["signals"]}["ADA"], "collapse_excluded")
        orders, log = lp.run(st, FakeMarket(T0, {"XLM": math.log(0.9)}, {}, flags={"XLM": True}), T0)
        self.assertEqual(orders, [])
        self.assertEqual(log["skips"][0]["reason"], "flagged")

    def test_rules_digest_guard(self):
        st = lp.new_state(T0)
        st["rules_digest"] = "x"
        with self.assertRaises(SystemExit):
            lp.run(st, FakeMarket(T0, {}, {}), T0)


if __name__ == "__main__":
    unittest.main()
