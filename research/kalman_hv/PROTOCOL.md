# KALMAN-HV — short-term strategies on high-volatility stocks

Frozen 2026-12-10 KST, before any real-data run.

- **Scope:** research only. Free data only (yfinance daily OHLCV, adjusted). No orders, broker or live systems. Raw prices are never committed.

## Question

Among the most volatile liquid US large-cap stocks, can simple, well-known short-term entry and exit rules earn returns after realistic costs? Two hurdles must both be cleared:

1. clear an absolute Sharpe bar; and
2. beat random entries into the same stocks with the same holding times.

## Data and periods

- **Universe source:** point-in-time S&P 500 membership (fja05680 file, as in `kalman_universe`).
- **Tickers excluded:**
  - re-entry suspects;
  - tickers whose price history starts more than 40 days after their first membership.
- **Survivorship:** free data misses some delisted members, about 81% coverage in 2018 rising to 95%. Results are therefore an upper bound.
- **Prices:** daily adjusted OHLCV from 2016-06-01.
- **Development period:** entries from 2018-01-02 to 2022-12-31.
- **Holdout:** entries from 2023-01-01 to 2026-08-31, the end of the membership file. The holdout is evaluated once.

## Stock selection (at each close t, using data up to t only)

A stock is in the high-volatility universe HV(t) when all of these hold:

- It is an S&P 500 member at t.
- It has at least 252 sessions of price history.
- Its close is at least $5.
- Its 20-session median dollar volume (close × volume) is at least $20M.
- Its 63-session annualised realised volatility of close-to-close log returns is in the top 20% of all names meeting the previous four conditions.

Every strategy also requires a trend filter: close(t) > SMA200(t).

## Trading rules (fixed parameters, from widely published rules; nothing tuned)

### S1 — RSI(2) pullback (Connors)
- **Entry signal:** RSI(2) < 10 (Wilder smoothing) at close t. Buy at the open of t+1.
- **Exit:** at the next open after a close above SMA5, or at the open after 10 sessions held.
- **Priority when signals exceed free slots:** lowest RSI(2) first.

### S2 — IBS reversal
- **Entry signal:** IBS = (C − L)/(H − L) < 0.15, and C < previous close, at close t. Buy at the open of t+1.
- **Exit:** at the next open after a close above the previous session's high, or at the open after 5 sessions held.
- **Priority:** lowest IBS first.

### S3 — volatility breakout (Williams, k = 0.5)
- **Orders:** at close t, the HV names passing the trend filter are ranked by 63-session volatility, and buy-stop orders go to the top N (N = free slots). The trigger is open(t+1) + 0.5 × (H − L)(t).
- **Fill:** a name fills on t+1 only if high(t+1) ≥ trigger, at max(open, trigger).
- **Exit:** at the open of t+2.

## Portfolio and costs (all strategies)

- **Slots:** 10 slots of 10% each, long only. A name cannot be held twice.
- **Accounting:** daily mark-to-market at closes. Each slot is treated as 10% of current equity. Uninvested capital earns 0, so exposure is reported.
- **Costs:** 10 bp and 25 bp per side, on each trade's 10% notional. The pass rule uses 25 bp, which suits high-volatility names.
- **Missing prices:** if a held name has no price on its exit day, it is closed at its last available close.

## Pass rule (per strategy; 3 strategies, Bonferroni α = 0.10/3 ≈ 0.033)

Both of these must hold in **both** the development and holdout periods:

1. Net daily Sharpe at 25 bp per side is at least 0.5.
2. **Random-entry placebo:** for every actual trade, draw a random name from the same HV universe that also passes the trend filter. Enter and exit it with the same timing: S1/S2 use the same entry open and exit open; S3 uses the entry-day open to the next open. Over 1000 draws, compare the actual mean gross trade return with the placebo means. The one-sided p-value must be below 0.033.

## Reported for every strategy and period

- CAGR, volatility, Sharpe and max drawdown at both cost levels;
- trade count, win rate, mean and median trade return, average hold, average exposure;
- return in 2022 (a bear market inside development);
- benchmarks: SPY buy-and-hold, and an equal-weight daily rebalanced HV universe, with no costs on either.
