# KALMAN-RULES — entry × exit grid for moving-average and RSI rules

Frozen 2026-12-10 KST, before any real-data run.

- **Scope:** research only. Free data (yfinance daily OHLC, ^IRX for cash). No orders. Raw prices are never committed.

## Question

For common MA and RSI entry signals, which exit rule works best? Does the ranking of entry/exit combinations hold up out of sample, once we correct for having tried 56 combinations?

## Markets

| | A: SPY timing | B: S&P 500 stocks |
|---|---|---|
| Asset(s) | SPY only. In a trade the book is 100% SPY; otherwise it is in T-bill. | Point-in-time S&P 500 members with close ≥ $5 and 20-session median dollar volume ≥ $20M (same exclusions as `kalman_hv`). 10 slots of 10%, most liquid signal first. Uninvested weight is in T-bill. |
| Development | 2010-01 to latest | 2018-01 to 2022-12 |
| Holdout | 1994-01 to 2009-12 | 2023-01 to 2026-08 |
| Cost per side | 5 bp (also reported at 0) | 25 bp (also reported at 10) |
| Benchmark | SPY buy-and-hold | SPY buy-and-hold |

For B, each combination is simulated once over the whole span and the daily returns are then split by date. A position open on 2022-12-31 is therefore carried into the holdout.

## Entry signals (events at close t; buy at the open of t+1)

| ID | Rule |
|---|---|
| E1 x50 | Close crosses above SMA50 |
| E2 x200 | Close crosses above SMA200 |
| E3 g20_100 | SMA20 crosses above SMA100 |
| E4 g50_200 | SMA50 crosses above SMA200 (golden cross) |
| E5 rsi2_10 | RSI(2) crosses below 10, while close > SMA200 |
| E6 rsi14_30 | RSI(14) crosses below 30, while close > SMA200 |
| E7 rsi14_x50 | RSI(14) crosses above 50, while close > SMA200 |
| E8 brk20 | Close crosses above SMA20, while close > SMA200 |

## Exit rules (condition at close t; sell at the open of t+1; 60-session maximum hold for all)

| ID | Rule |
|---|---|
| X1 hold5 | 5 sessions held |
| X2 hold20 | 20 sessions held |
| X3 sma5 | close > SMA5 (mean-reversion exit) |
| X4 rsi2_70 | RSI(2) > 70 |
| X5 below50 | close < SMA50 |
| X6 trail | close < highest close since entry − 3 × ATR(14) |
| X7 tp_sl | close ≥ entry × 1.10 or close ≤ entry × 0.95 |

That gives 8 × 7 = 56 combinations per market.

## Statistics (per market)

- **Measure:** daily excess return over T-bill. In the development period, each combination is scaled to SPY's development volatility, and d_k = scaled return − SPY excess return.
- **Development test:** White's Reality Check on max_k mean(d_k), using a stationary bootstrap (mean block 20 days, 1000 draws).
- **Selection:** the combination with the best development Sharpe at the main cost.
- **Holdout test:** the selected combination's holdout d (using the development scale factor). Its mean must be above 0, with a one-sided stationary-bootstrap p below 0.10.
- **A market passes only if** the development Reality Check p is below 0.10 and the selected combination passes the holdout test.

## Also reported

- Sharpe of all 56 combinations in both periods, at both costs.
- The mean Sharpe by exit rule and by entry rule.
- The Spearman rank correlation of the 56 combinations' Sharpes between development and holdout. This measures whether "which rule is better" is stable.
- Trade counts, win rates and exposure.
