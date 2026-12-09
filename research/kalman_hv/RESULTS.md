# KALMAN-HV: results

- Runs: GitHub Actions 48354465136 (main run) and 48355438530 (same results, plus data diagnostics).
- Repository: insk1285/KALMAN.
- Data: 547 tickers (82 excluded as suspects or late price starts), 2016-06 to 2026-12-09.
- The HV universe averaged 85.5 names a day.
- Protocol: PROTOCOL.md, frozen before the run. Nothing was re-tuned afterwards.

## Verdict: all three strategies rejected

| Strategy | Dev Sharpe 10bp / 25bp | Hold Sharpe 10bp / 25bp | Placebo p dev / hold | Pass |
|---|---|---|---|---|
| S1 RSI(2) pullback | −0.48 / −0.90 | 0.79 / 0.28 | 0.96 / 0.10 | no |
| S2 IBS reversal | 0.18 / −0.51 | −0.08 / −0.90 | 0.19 / 0.96 | no |
| S3 volatility breakout | −0.79 / −2.99 | −0.15 / −1.99 | 1.00 / 1.00 (biased, see below) | no |

The pass rule required a Sharpe of at least 0.5 at 25 bp and a placebo p below 0.033, in both periods.

**Benchmarks (no costs):**

| | Dev Sharpe | Holdout Sharpe |
|---|---|---|
| SPY buy-and-hold | 0.52 | 1.43 |
| Equal-weight HV universe | 0.40 | 1.08 |

## Trade statistics (10 bp)

| | Trades | Win rate | Mean gross | Median gross | Avg hold | Exposure | 2022 |
|---|---|---|---|---|---|---|---|
| S1 dev | 1,260 | 61% | −0.16% | +0.82% | 4.3 d | 43% | −14.0% |
| S1 hold | 1,242 | 65% | +0.64% | +1.08% | 4.1 d | 55% | |
| S2 dev | 2,389 | 61% | +0.28% | +0.95% | 3.5 d | 66% | −0.8% |
| S2 hold | 2,061 | 58% | +0.16% | +0.75% | 3.5 d | 78% | |
| S3 dev | 4,975 | 52% | +0.09% | +0.09% | 1 d | 40% | −25.3% |
| S3 hold | 3,888 | 52% | +0.18% | +0.13% | 1 d | 42% | |

## Reading

1. **High win rates, thin edges.** The mean-reversion rules win about 60% of trades, but losses are larger than wins. The mean trade earns 0.1–0.6%, which is about the same size as the 0.2–0.5% round-trip cost.
2. **Unstable across regimes.** S1 worked in the 2023–2026 bull market (Sharpe 0.79 at 10 bp) and lost in 2018–2022, including −14% in 2022. That is the typical behaviour of buy-the-dip rules: they pay while the trend holds and fail when it breaks.
3. **Breakout.** The average gain per trade (0.09–0.18%) is far below the cost.
4. **Placebo note for S3.** Breakout fills only happen on days when prices rise intraday. The placebo enters random names at the open on those same days, so it implicitly knows the day will rise. That biases S3's placebo p upward. The S3 verdict does not depend on it, because S3 fails the Sharpe criterion by a wide margin.

## Data diagnostics (read-only, added after the first run; no rule changed)

- **Placebo pool:** 98,792 stock-days of open-to-next-open returns. Mean 0.054% a day, median 0.072%, 0.1–99.9% range −13% to +14%. Only one move exceeds 50% (MRNA 2026-08-18), and 17 HV rows have inconsistent OHLC. The data is clean enough, so the results are not data errors.
- **All of the HV universe's average return came overnight.** Close-to-open averaged +0.057% a day, while open-to-close averaged −0.007%. This matches the published overnight-return anomaly. It is not tradable here: a daily round trip at 25 bp per side costs 0.5%, against roughly 0.06% earned.

## Limitations

- Survivorship: free data misses some delisted members, so the results are an upper bound.
- No borrow or short-side rules were tested.
- Fills are at daily open or trigger prices, with no intraday slippage model beyond the per-side cost.
