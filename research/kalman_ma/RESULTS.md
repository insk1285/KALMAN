# KALMAN-MA: results

- Run: GitHub Actions 48358401332, repository insk1285/KALMAN.
- Data: 546 tickers, 2015-01 to 2026-12-09.
- Protocol: PROTOCOL.md, frozen before the run.

## Verdict: no moving average passes, and "MA-respecting" is not a persistent stock trait

### T1 persistence

For each moving average and period:

- **Events** is the total number of support events.
- **Top-minus-bottom** is the monthly mean 10-day outcome of the top score quintile minus the bottom quintile.
- **IC** is the mean monthly rank correlation between score and outcome, with its t-statistic in brackets.

| MA | Period | Events | Top-minus-bottom | p | IC (t) |
|---|---|---|---|---|---|
| SMA20 | dev | 17,209 | −0.20% | 0.66 | 0.007 (0.3) |
| SMA20 | hold | 19,743 | −0.23% | 0.96 | −0.016 (−1.2) |
| SMA50 | dev | 9,158 | −0.59% | 0.87 | −0.032 (−1.6) |
| SMA50 | hold | 10,619 | +0.23% | 0.15 | 0.002 (0.1) |
| SMA200 | dev | 3,562 | −0.04% | 0.52 | −0.039 (−1.2) |
| SMA200 | hold | 4,387 | −0.70% | 0.89 | −0.026 (−1.2) |

In 5 of 6 cases, the stocks that bounced best in the past bounced **worse** next time. None of the differences is significant. A stock's past bounce record does not predict its next bounce.

### T2 strategy

Net daily Sharpe:

| MA | Period | Top-score stocks, 10 / 25 bp | All events, 10 / 25 bp | Placebo p |
|---|---|---|---|---|
| SMA20 | dev | 0.33 / −0.11 | 0.37 / −0.13 | 0.30 |
| SMA20 | hold | −0.19 / −0.76 | −0.23 / −0.82 | 0.92 |
| SMA50 | dev | −0.33 / −0.75 | −0.41 / −0.87 | 0.86 |
| SMA50 | hold | 0.59 / 0.05 | 0.24 / −0.32 | 0.33 |
| SMA200 | dev | −0.41 / −0.70 | −0.10 / −0.49 | 0.91 |
| SMA200 | hold | 0.38 / −0.01 | 0.56 / −0.01 | 0.58 |

For comparison, SPY buy-and-hold had a Sharpe of 0.51 in development and 1.43 in the holdout.

## Reading

- The average 10-day outcome after any MA touch-and-hold was 0.0–0.6%. That is no better than simply holding the market over 10 days, and less than the round-trip cost at 25 bp.
- Win rates were about 46–52%, a coin flip.
- Selecting "stocks that respect the MA" by their own past bounces added nothing in the development period. The one favourable holdout case (SMA50) was not significant (p = 0.15) and does not replicate in development.
- **Conclusion:** on daily data for S&P 500 stocks, an apparent tendency to "respect" a moving average looks like randomness in hindsight, not a tradable property.

## Limitations

- Survivorship bias: the results are an upper bound.
- Fixed thresholds only (0.5% touch band, 10-day horizon, 3% stop). No variant was tuned.
