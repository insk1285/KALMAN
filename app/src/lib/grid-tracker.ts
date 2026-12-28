import type { GridSummary } from "./types";

/** One engine run: [time (UTC ISO), account value ₩, filled steps]. */
export type EquityRow = [string, number, number];

/** Pre-registered evaluation (G2_PREREG.md, G3_PREREG.md): 90 days against a 3% deposit. */
export const EVAL_DAYS = 90;
export const DEPOSIT_RATE = 0.03;

const DAY = 86_400_000;
/** The engine is scheduled every 30 minutes and has skipped up to 2.3 hours, so 4 hours means stuck. */
export const STALE_MS = 4 * 3.6e6;

/** Parse the engine's equity.csv; malformed rows are dropped. */
export function parseEquityCsv(text: string): EquityRow[] {
  return text.trim().split("\n").slice(1).flatMap((line): EquityRow[] => {
    const [t, e, h] = line.trim().split(",");
    return t && e && Number.isFinite(Date.parse(t)) && Number.isFinite(+e) ? [[t, +e, +h || 0]] : [];
  });
}

/** Peak profit, current and maximum drawdown (₩) over the recorded runs plus the current value. */
export function drawdown(rows: EquityRow[], initial: number, current: { t: string; equity: number; held: number }) {
  const all = [...new Map([...rows, [current.t, current.equity, current.held] as EquityRow].map((r) => [Date.parse(r[0]), r])).entries()]
    .sort((a, b) => a[0] - b[0]);
  let peak = initial, max = 0, maxHeld = 0;
  for (const [, [, equity, held]] of all) {
    peak = Math.max(peak, equity);
    max = Math.max(max, peak - equity);
    maxHeld = Math.max(maxHeld, held);
  }
  return { peak: peak - initial, now: peak - current.equity, max, maxHeld, points: all.length };
}

export function trackGrid(g: GridSummary, history: EquityRow[], now: number) {
  const { account: a, rules: r } = g;
  const lots = g.coins.flatMap((c) =>
    c.levels.filter((l) => l.state === "sell").map((l) => ({
      coin: c.coin, k: l.k, qty: l.qty, buy: l.buy, sell: l.sell, since: l.since_utc,
      pnl: l.qty * c.bid * (1 - r.fee) - l.cost_krw,
      ifSold: l.qty * l.sell * (1 - r.fee) - l.cost_krw,
      toSellPct: (l.sell / c.bid - 1) * 100,
    })),
  ).sort((x, y) => x.pnl - y.pnl);
  const waiting = g.coins.flatMap((c) =>
    c.levels.filter((l) => l.state === "buy").map((l) => ({ coin: c.coin, k: l.k, buy: l.buy, toBuyPct: (l.buy / c.ask - 1) * 100 })),
  ).sort((x, y) => y.toBuyPct - x.toBuyPct);

  const net = a.equity_krw - a.initial_krw;
  const cost = g.coins.reduce((s, c) => s + c.held_cost_krw, 0);
  const floating = a.positions_krw - cost;
  const total = r.coins.length * r.levels;

  const start = Date.parse(g.started_utc);
  const days = Math.max(0, (now - start) / DAY);
  const interest = (d: number) => (a.initial_krw * DEPOSIT_RATE * d) / 365;
  const target = interest(EVAL_DAYS);

  const sells = g.orders.filter((o) => o.reason === "grid_sell");
  const last = sells[0];
  // Newest first: the buy that opened the last sold step is the next older fill of the same step.
  const opened = last && g.orders.slice(g.orders.indexOf(last) + 1).find((o) => o.reason === "grid_buy" && o.coin === last.coin && o.level === last.level);
  const at = (kst: string) => Date.parse(`${kst.replace(" ", "T")}+09:00`);

  return {
    net, floating, cost, realized: a.realized_krw,
    /** The parts must add up to the whole; anything else is a bookkeeping error worth showing. */
    reconciles: Math.abs(net - (a.realized_krw + floating)) < 1,
    dd: drawdown(history, a.initial_krw, { t: g.last_run_utc ?? g.started_utc, equity: a.equity_krw, held: lots.length }),
    target, progress: net / target, days, accrued: interest(Math.min(days, EVAL_DAYS)), evalAt: new Date(start + EVAL_DAYS * DAY).toISOString(),
    stale: !g.last_run_utc || now - Date.parse(g.last_run_utc) > STALE_MS,
    lots, waiting, total,
    trips: g.coins.reduce((s, c) => s + c.levels.reduce((t, l) => t + l.round_trips, 0), 0),
    lastTrip: last ? { coin: last.coin, k: last.level, pnl: Number(last.pnl_krw), hours: opened ? (at(last.time_kst) - at(opened.time_kst)) / 3.6e6 : null } : null,
  };
}
