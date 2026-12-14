import assert from "node:assert/strict";
import { test } from "node:test";
import { analyzeCoin, breadthSeries, buildRadar, findEvent, missingHours, toGrid, type Candle } from "../src/lib/market-core.ts";

const P = { crashR24: Math.log(0.95), crashR3: Math.log(0.98), breadth: 0.6, ageHours: 6, linkHours: 24 };
const H = 3_600_000;
const T0 = Date.UTC(2026, 11, 1, 0);
const iso = (ms: number) => new Date(ms).toISOString().slice(0, 19);

function series(closes: number[], start = T0): Candle[] {
  return closes.map((c, i) => ({ t: iso(start + i * H), o: c, h: c * 1.001, l: c * 0.999, c, v: 1e6 }));
}

test("missingHours counts gaps", () => {
  const s = series([1, 1, 1, 1]);
  s.splice(2, 1);
  assert.equal(missingHours(s), 1);
});

test("toGrid forward-fills missing hours without inventing prices", () => {
  const s = series([10, 11, 12]);
  s.splice(1, 1);
  const g = toGrid(s, T0 + 2 * H, 3);
  assert.deepEqual(g.map((x) => x?.c), [10, 10, 12]);
  assert.equal(g[1]?.v, 0);
});

test("analyzeCoin computes log returns from completed candles", () => {
  const closes = Array.from({ length: 100 }, () => 100);
  closes[99] = 90; // last hour drop
  const c = analyzeCoin("X", series(closes), null, null);
  assert.ok(Math.abs(c.r3 - Math.log(0.9)) < 1e-12);
  assert.ok(Math.abs(c.r24 - Math.log(0.9)) < 1e-12);
});

test("breadth and event: 60% of coins crashing opens an event with age", () => {
  const flat = Array.from({ length: 150 }, () => 100);
  const crash = flat.map((x, i) => (i >= 140 ? 90 : x)); // -10% from hour 140
  const data = ["A", "B", "C", "D", "E"].map((coin, k) => ({ coin, candles: series(k < 3 ? crash : flat), price: null, book: null }));
  const r = buildRadar(data, P);
  assert.equal(r.breadthNow, 0.6);
  assert.ok(r.event);
  assert.equal(r.event!.start, iso(T0 + 140 * H));
  assert.equal(r.event!.ageHours, 9);
  assert.equal(r.event!.pastAgeGate, true);
  assert.deepEqual(r.coins.filter((c) => c.crashFlag).map((c) => c.coin).sort(), ["A", "B", "C"]);
});

test("below-threshold breadth creates no event", () => {
  const flat = Array.from({ length: 150 }, () => 100);
  const crash = flat.map((x, i) => (i >= 140 ? 90 : x));
  const data = ["A", "B", "C", "D", "E"].map((coin, k) => ({ coin, candles: series(k < 2 ? crash : flat), price: null, book: null }));
  const r = buildRadar(data, P);
  assert.equal(r.breadthNow, 0.4);
  assert.equal(r.event, null);
});

test("events separated by more than 24h are not linked", () => {
  const s = [
    { t: iso(T0), v: 0.7 },
    { t: iso(T0 + 30 * H), v: 0.7 },
    { t: iso(T0 + 31 * H), v: 0.1 },
  ];
  const e = findEvent(s, P)!;
  assert.equal(e.start, iso(T0 + 30 * H));
  assert.equal(e.active, false);
  assert.equal(e.linked, true);
});

test("breadthSeries uses all coins as denominator", () => {
  const g = new Map([
    ["A", toGrid(series(Array.from({ length: 80 }, (_, i) => (i > 75 ? 90 : 100))), T0 + 79 * H, 80)],
    ["B", toGrid(series(Array.from({ length: 80 }, () => 100)), T0 + 79 * H, 80)],
  ]);
  const b = breadthSeries(g, P);
  assert.equal(b[b.length - 1].v, 0.5);
});

test("r24 uses clock hours when a coin has missing candles", () => {
  // 100 before hour 120, 110 for hours 120-139, 80 from hour 140. Hours 130-139 are missing.
  // Clock: 24h before hour 149 is hour 125 (110). Row-index 24 back would be hour 115 (100).
  const closes = Array.from({ length: 150 }, (_, i) => (i >= 140 ? 80 : i >= 120 ? 110 : 100));
  const gappy = series(closes).filter((_, i) => i < 130 || i >= 140);
  const r = buildRadar([{ coin: "X", candles: gappy, price: null, book: null }], P);
  const x = r.coins[0];
  assert.ok(Math.abs(x.r24 - Math.log(80 / 110)) < 1e-12, `r24=${x.r24}`);
  assert.equal(x.missingHours, 10);
});
