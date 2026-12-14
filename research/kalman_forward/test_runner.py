"""Offline tests for the forward runner's export and CSV rendering (no network)."""
import unittest
from datetime import datetime

import runner

CFG = {"version": "G137.1", "prospective_start_utc": "2026-12-13T15:00:00+00:00",
       "rules": ["target120", "hold72"]}


def account(rule, held, ledger, cash_delta_sum):
    # Shape written by grid_g130_paper.Paper.save (payload only; checksum unused here).
    return {"payload": {
        "rule": rule, "n": 6, "cash": 1_000_000 + cash_delta_sum, "nav": 7_200_000 + 50.0, "bars": 3, "mdd": -0.001,
        "ledger": ledger,
        "books": {"BTC": {"cost": 6006.0 if held else 0.0, "real": 120.0, "held": held}},
    }}


class ExportTest(unittest.TestCase):
    def test_lots_fills_and_cash(self):
        held = {"-3": [60_000_000.0, 67_200_000.0, 0.0001, 6006.0, 1, "2026-12-14T03:00:00"]}
        ledger = [
            dict(time="2026-12-14T03:00:00", coin="BTC", slot=-3, side="buy", units=1, price=60_000_000.0,
                 qty=0.0001, cash_delta=-6006.0, pnl=0.0, reason="model_admission", entry="2026-12-14T03:00:00", prob=0.981),
            dict(time="2026-12-14T05:00:00", coin="BTC", slot=-4, side="sell", units=1, price=61_000_000.0,
                 qty=0.0001, cash_delta=6093.9, pnl=87.9, reason="target", entry="2026-12-13T20:00:00"),
        ]
        bundle = {"payload": {"accounts": {
            "target120": account("target120", held, ledger, 87.9),
            "hold72": account("hold72", held, [], 0.0),
        }}}
        summary = {"asof_utc": "2026-12-14T06:12:00+00:00", "capture_end_exclusive_utc": "2026-12-14T06:00:00Z",
                   "accounts": {"target120": {"mdd": -0.1, "liq_ret": 0.01, "cycles": 1}}}
        out = runner.export(bundle, summary, CFG)
        self.assertEqual(out["schema"], "kalman-paper-state/1")
        self.assertTrue(out["paper_only"])
        self.assertEqual(out["actual_orders"], 0)
        self.assertEqual(out["scored_hours"], 3)
        a = {x["rule"]: x for x in out["accounts"]}
        # cash = TOTAL + sum of ledger cash deltas
        self.assertAlmostEqual(a["target120"]["cash_krw"], 7_200_000 - 6006.0 + 6093.9)
        self.assertEqual(a["target120"]["open_orders"], 1)
        self.assertEqual(a["target120"]["fills"], 1)  # buys only
        self.assertEqual(a["target120"]["cycles"], 1)
        lots = {l["rule"]: l for l in out["open_lots"]}
        self.assertEqual(lots["target120"]["target_price"], 67_200_000.0)
        self.assertNotIn("target_price", lots["hold72"])  # time exit only
        self.assertEqual(lots["target120"]["entry_utc"], "2026-12-14T03:00:00Z")
        # newest fill first, times marked UTC
        self.assertEqual([f["side"] for f in out["recent_fills"]], ["sell", "buy"])
        self.assertTrue(all(f["time"].endswith("Z") for f in out["recent_fills"]))

    def test_missing_account_is_initial_state(self):
        out = runner.export({"payload": {"accounts": {"target120": None, "hold72": None}}}, {}, CFG)
        self.assertEqual(out["scored_hours"], 0)
        self.assertTrue(all(x["cash_krw"] == runner.TOTAL for x in out["accounts"]))


class RenderTest(unittest.TestCase):
    def test_crlf_and_float_repr(self):
        rows = [(datetime(2025, 9, 4, 8), 154333000.0, 154667000.0, 154220000.0, 154384000.0, 25.74273449)]
        self.assertEqual(runner.render(rows, "\r\n"),
                         b"time,open,high,low,close,volume\r\n"
                         b"2025-09-04T08:00:00,154333000.0,154667000.0,154220000.0,154384000.0,25.74273449\r\n")


if __name__ == "__main__":
    unittest.main()
