/**
 * Split-allocation view: only the exchange cash gives up the cash yield.
 *
 * All-cash:    the whole budget earns the cash rate.
 * Split:       exchange cash runs the strategy (earning no interest), the rest earns the cash rate.
 * Excess = split - all-cash = strategy profit - interest the exchange cash would have earned.
 *
 * Cash interest compounds annually over the period, matching the research comparison
 * (excess_vs_cash_{k}pct_krw), so `exchange === total` reproduces those numbers.
 */
export const PERIOD_DAYS: Record<string, number> = { full450: 450, full180: 180 };

export function cashInterest(principal: number, ratePct: number, days: number): number {
  return principal * ((1 + ratePct / 100) ** (days / 365) - 1);
}

export interface SplitResult {
  exchange: number;
  external: number;
  profit: number;
  forgone: number;
  splitTotal: number;
  allCashTotal: number;
  excess: number;
  /** Strategy profit as an annualized rate on the exchange cash; also the break-even cash rate. */
  exchangeAnnualPct: number;
}

export function splitVsCash(profit: number, exchange: number, total: number, ratePct: number, days: number): SplitResult {
  const external = total - exchange;
  const forgone = cashInterest(exchange, ratePct, days);
  const splitTotal = profit + cashInterest(external, ratePct, days);
  const allCashTotal = cashInterest(total, ratePct, days);
  const growth = 1 + profit / exchange;
  return {
    exchange,
    external,
    profit,
    forgone,
    splitTotal,
    allCashTotal,
    excess: splitTotal - allCashTotal,
    exchangeAnnualPct: growth > 0 ? (growth ** (365 / days) - 1) * 100 : -100,
  };
}
