# KALMAN-MA — do some stocks reliably bounce off moving averages?

Frozen 2026-12-10 KST, before any real-data run.

- **Scope:** research only. Free data (yfinance daily OHLCV, adjusted). No orders and no live systems. Raw prices are never committed.

## Question

Is "respecting a moving average" a persistent trait of individual stocks? If a stock bounced well off its moving average in the past (measured only on information available at the time), does it bounce better than other stocks next time? And can a long-only rule that trades only those stocks earn money after costs?

## Universe and data

- **Universe:** point-in-time S&P 500 members, with the same exclusions as `kalman_hv`.
- **Liquidity filter:** close at least $5, and 20-session median dollar volume at least $20M.
- **Prices:** from 2015-01-01. Everything before the evaluation periods is used only to build scores.
- **Survivorship:** results are an upper bound (see `kalman_universe`).
- **Development period:** events from 2019-07-01 to 2022-12-31.
- **Holdout:** events from 2023-01-01 to 2026-08-31. It is evaluated once.
- **Moving averages tested:** SMA 20, 50 and 200, each separately (3 hypotheses).

## Support event for SMA n, at close t (data up to t only)

All of the following must hold on day t:

- the stock passes the universe and liquidity filters;
- the closes of the previous 5 sessions were all above SMA_n;
- SMA_n(t) > SMA_n(t − 10), so the average is rising;
- low(t) ≤ 1.005 × SMA_n(t), so the price touched the average;
- close(t) ≥ SMA_n(t), so it held.

**Outcome:** y = close(t + 10) / open(t + 1) − 1. It is known at t + 10.

## Stock support score at date t

For each stock:

- Take all of that stock's own support events for the same MA that occurred in [t − 756, t − 10] sessions, so their outcomes had matured by t.
- Let n be the number of events and m the mean of their outcomes.
- Let g be the pooled mean outcome over all stocks' events in the same window.
- score = (n·m + 10·g) / (n + 10), a shrinkage toward the pooled mean. The score is valid only if n ≥ 3.
- **Quintiles:** each day, stocks with a valid score are ranked; the top quintile is "MA-respecting".

## Tests per MA (α = 0.10 / 3 ≈ 0.033), each in both periods

**T1 persistence**
- Compute the monthly mean outcome of events by top-quintile stocks minus that of bottom-quintile stocks.
- Its mean must be above 0, with a one-sided block-bootstrap p below 0.033 (block 6 months, 5000 draws).
- The monthly mean Spearman IC between score and outcome is also reported.

**T2 strategy**
- Trade only events of top-quintile stocks: buy at the open of t + 1, highest score first.
- Use 10 slots of 10%, with no duplicate names.
- Exit at the next open after a close below 0.97 × SMA_n, or at the open after 10 sessions held.
- Net daily Sharpe at 25 bp per side must be at least 0.5.
- It must also beat the same rule trading all events (most liquid first).
- Also reported: Sharpe at 10 bp, trade statistics, and a random-entry placebo p. The placebo uses the same entry and exit opens, with random names from the liquid members whose SMA_n is rising and whose close is above it.

**An MA passes only if T1 and T2 both pass in both periods.**
