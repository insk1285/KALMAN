import assert from "node:assert/strict";
import { test } from "node:test";
import { drawdown, parseEquityCsv, trackGrid } from "../src/lib/grid-tracker.ts";
import type { GridSummary } from "../src/lib/types.ts";

const T0 = "2026-12-14T00:00:00Z";
const FEE = 0.0005;

/** One coin, two steps: step 1 bought, sold (+), bought again; bid below the buy price. */
function sample(): GridSummary {
  const qty = 100, cost = 10_000 * (1 + FEE), bid = 95;
  const sold = qty * 103 * (1 - FEE) - cost;
  const cash = 100_000 + sold - cost;
  const positions = qty * bid * (1 - FEE);
  const o = (order_id: string, time_kst: string, reason: string, pnl_krw = "") => ({ order_id, time_kst, coin: "AAA", side: "", reason, level: "1", price: "", qty: "", krw: "", fee_krw: "", cash_after: "", pnl_krw, note: "" });
  return {
    schema: "kalman-grid-paper/1", paper_only: true, actual_orders: 0, rules_digest: "",
    rules: { coins: ["AAA"], step: 0.03, levels: 2, unit_krw: 10_000, fee: FEE },
    started_utc: T0, last_run_utc: "2026-12-24T00:00:00Z", runs: 3,
    account: { id: "X", initial_krw: 100_000, cash_krw: cash, positions_krw: positions, equity_krw: cash + positions, return_pct: 0, realized_krw: sold, fees_krw: 0, buys: 2, sells: 1, rejected: 0 },
    coins: [{ coin: "AAA", anchor: 103, bid, ask: 96, from_anchor_pct: 0, held_qty: qty, held_cost_krw: cost, held_value_krw: positions, levels: [
      { k: 1, buy: 100, sell: 103, state: "sell", since_utc: T0, qty, cost_krw: cost, round_trips: 1 },
      { k: 2, buy: 94, sell: 100, state: "buy", since_utc: T0, qty: 0, cost_krw: 0, round_trips: 0 },
    ] }],
    orders: [o("3", "2026-12-20 09:00:00", "grid_buy"), o("2", "2026-12-18 09:00:00", "grid_sell", String(sold)), o("1", "2026-12-17 03:00:00", "grid_buy")],
  };
}
const NOW = Date.parse("2026-12-24T01:00:00Z");

test("net P/L is realized plus floating, and the lots add up to floating", () => {
  const t = trackGrid(sample(), [], NOW);
  assert.ok(t.reconciles);
  assert.ok(Math.abs(t.net - (t.realized + t.floating)) < 1e-6);
  assert.ok(Math.abs(t.lots.reduce((s, l) => s + l.pnl, 0) - t.floating) < 1e-6);
  assert.ok(t.floating < 0 && t.realized > 0);
});

test("a net P/L that is not the sum of its parts is flagged", () => {
  const g = sample();
  g.account.equity_krw += 9_800;
  assert.equal(trackGrid(g, [], NOW).reconciles, false);
});

test("target is 90 days of 3% interest on the starting cash", () => {
  const t = trackGrid(sample(), [], NOW);
  assert.ok(Math.abs(t.target - (100_000 * 0.03 * 90) / 365) < 1e-9);
  assert.equal(t.evalAt, "2027-03-14T00:00:00.000Z");
});

test("last round trip pairs the sell with the buy that opened it", () => {
  const t = trackGrid(sample(), [], NOW);
  assert.equal(t.trips, 1);
  assert.equal(t.lastTrip?.hours, 30);
});

test("nearest buy, and stale after four hours", () => {
  const t = trackGrid(sample(), [], NOW);
  assert.equal(t.waiting[0].k, 2);
  assert.ok(Math.abs(t.waiting[0].toBuyPct - (94 / 96 - 1) * 100) < 1e-9);
  assert.equal(t.stale, false);
  assert.equal(trackGrid(sample(), [], NOW + 4 * 3.6e6).stale, true);
});

test("drawdown is measured from the running peak, starting at the initial cash", () => {
  const rows = parseEquityCsv("time_utc,equity_krw,held_steps\n2026-12-14T00:00:00Z,99,1\n2026-12-15T00:00:00Z,110,3\n2026-12-16T00:00:00Z,104,2\nbroken\n");
  assert.equal(rows.length, 3);
  const d = drawdown(rows, 100, { t: "2026-12-17T00:00:00Z", equity: 107, held: 1 });
  assert.deepEqual([d.peak, d.now, d.max, d.maxHeld, d.points], [10, 3, 6, 3, 4]);
});
