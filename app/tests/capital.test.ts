import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { cashInterest, splitVsCash } from "../src/lib/capital.ts";

const snap = JSON.parse(readFileSync(new URL("../data/snapshot.json", import.meta.url), "utf8"));
const TOTAL = 7_200_000;

test("exchange = whole budget reproduces the research cash comparison", () => {
  for (const r of snap.performance.comparison.filter((x: { scenario: string }) => x.scenario === "all")) {
    const days = r.period === "full450" ? 450 : 180;
    for (const k of [2, 3, 4]) {
      const s = splitVsCash(r.profit_krw, TOTAL, TOTAL, k, days);
      assert.ok(Math.abs(s.excess - r[`excess_vs_cash_${k}pct_krw`]) < 1, `${r.period} ${r.rule} ${k}%`);
    }
  }
});

test("split: excess = profit - interest forgone on exchange cash only", () => {
  const s = splitVsCash(251_096, 1_000_000, TOTAL, 3, 450);
  assert.ok(Math.abs(s.forgone - cashInterest(1_000_000, 3, 450)) < 1e-6);
  assert.ok(Math.abs(s.excess - (251_096 - s.forgone)) < 1e-6);
  assert.ok(s.excess > 200_000);
  assert.equal(s.external, 6_200_000);
  // 25.1% over 450 days ≈ 19.9% a year
  assert.ok(s.exchangeAnnualPct > 19 && s.exchangeAnnualPct < 21);
});

test("losses give a negative excess and a bounded rate", () => {
  const s = splitVsCash(-50_000, 1_000_000, TOTAL, 3, 180);
  assert.ok(s.excess < -50_000);
  assert.ok(s.exchangeAnnualPct < 0);
});
