# KALMAN-TARGET — can the frozen candidate reach about 20% a year?

Frozen 2026-12-10 KST, before any run.

- **Scope:** research only, free data, no orders. Leverage is simulated, never executed.

## Idea

The candidate (1/3 Kalman trend, 1/3 macro vote, 1/3 risk parity; robust BASE) earned about 10% a year with about 9% volatility. Its return per unit of risk was good, but its risk level was low. The only honest way to target about 20% a year with the same edge is to take more risk: scale the whole book up with leverage, and pay for the borrowing. Positions are re-set every month, so nothing is held on autopilot.

## Construction

1. Start from the candidate's daily net returns r_t. This is the robust BASE as already published, with costs of 10 bp on its own turnover and T-bill earned on cash.
2. At each month-end d:
   - Volatility estimate: σ̂ = 63-session realised volatility of r up to d, annualised.
   - Leverage: L = min(3, target / σ̂), applied from the next session through the following month-end.
3. Levered daily return = L·r_t − max(L − 1, 0)·(cash_t + 0.50%/252), minus 10 bp × |L_new − L_old| on each change day. The 0.50% a year spread on borrowed money and the 10 bp re-leveraging cost are assumptions, chosen to be conservative for margin or futures.
4. **Volatility targets:** 10% (≈ unlevered), 12.5%, 15%, 17.5%, 20% and 25%.

## Periods

- **Development:** 2010-01 to latest.
- **Holdout:** 2003-07 to 2009-12, never used for any choice.

## Selection and check

1. **Selection:** the smallest target whose development CAGR is at least 20%. If none, report the closest.
2. **Holdout check for that target:**
   - CAGR of at least 10%;
   - max drawdown better than SPY's in the holdout;
   - 2008 calendar return above SPY's.

## Reported for every target, both periods

- CAGR, volatility, Sharpe, max drawdown;
- worst month, share of losing months;
- share of calendar years at or above 20%;
- average leverage;
- 2008, 2020 and 2022 returns.

**Comparisons:** SPY, QQQ, and a synthetic 2× SPY rebalanced daily, with the same financing cost on the borrowed 1×.
