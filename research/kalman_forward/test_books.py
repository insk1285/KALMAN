"""Offline tests for books.py (no network)."""
import json
import tempfile
import unittest
from pathlib import Path

import books


def book(market="KRW-TEST"):
    # mid 1000.5; bids 1000,999,... each 10 units; asks 1001,1002,... each 10 units
    units = [dict(bid_price=1000 - i, bid_size=10.0, ask_price=1001 + i, ask_size=10.0) for i in range(30)]
    return dict(market=market, timestamp=1797232337042, orderbook_units=units)


class BooksTest(unittest.TestCase):
    def test_walk_average_price(self):
        lv = [(100.0, 1.0), (99.0, 10.0)]
        self.assertEqual(books.walk(lv, 50), 100.0)            # inside first level
        self.assertAlmostEqual(books.walk(lv, 199), 199 / (1 + 99 / 99))  # 100 + 99 KRW
        self.assertIsNone(books.walk(lv, 10_000))             # book too thin

    def test_metrics(self):
        r = books.metrics(book(), "2026-12-14T03:12:00+00:00")
        self.assertEqual(r["coin"], "TEST")
        self.assertEqual(r["tick"], 1)
        self.assertEqual(r["spread_ticks"], 1)
        self.assertAlmostEqual(r["spread_bp"], round(1 / 1000.5 * 1e4, 3))
        # 6,000 KRW sells into 1000 (10 units = 10,000 KRW) -> slippage = half spread
        self.assertAlmostEqual(r["sell_slip_6000_bp"], round(0.5 / 1000.5 * 1e4, 3))
        self.assertEqual(r["sell_vs_bid_6000_bp"], 0.0)  # fully inside the best bid
        # 1M KRW exceeds the 30-level book (~295k KRW per side) -> too thin
        self.assertIsNone(r["sell_slip_1000000_bp"])
        self.assertEqual(r["bid_depth_10pm_krw"], sum((1000 - i) * 10 for i in range(30) if 1000 - i >= 1000.5 * 0.99))

    def test_crossed_book_rejected(self):
        b = book()
        b["orderbook_units"][0]["ask_price"] = 990
        with self.assertRaises(ValueError):
            books.metrics(b, "2026-12-14T03:12:00+00:00")

    def test_append_and_summary(self):
        with tempfile.TemporaryDirectory() as td:
            st = Path(td)
            for h in ("03", "04"):
                books.append(st, [books.metrics(book(), f"2026-12-14T{h}:12:00+00:00")])
            s = books.summarize(st)
            self.assertEqual(s["snapshots"], 2)
            c = s["coins"]["TEST"]
            self.assertEqual(c["n"], 2)
            self.assertEqual(c["sell_slip_1000000"]["too_thin"], 2)
            self.assertEqual(c["over_strict_share"], 0.0)
            json.dumps(s)  # serializable


if __name__ == "__main__":
    unittest.main()
