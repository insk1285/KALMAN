# KALMAN-TARGET: results

- Run: GitHub Actions 48398935474, repository insk1285/KALMAN.
- Data: through 2026-12-09.
- Protocol: PROTOCOL.md, frozen before the run.

## Verdict

The 20% volatility target is selected. It passes the pre-registered checks, but the holdout CAGR is about 11%, not 20%.

| Target vol | Period | CAGR | Vol | Sharpe | Max DD | Worst month | Losing months | Years ≥ 20% | Avg leverage | 2008 / 2022 |
|---|---|---|---|---|---|---|---|---|---|---|
| 10% | dev | 11.9% | 11.3% | 1.05 | −18.8% | −10.0% | 33% | 18% | 1.22 | 2022 −14.5% |
| 10% | hold | 7.7% | 10.5% | 0.76 | −21.0% | −6.8% | 40% | 0% | 1.17 | 2008 −11.5% |
| 15% | dev | 16.6% | 16.9% | 0.99 | −27.5% | −15.0% | 34% | 53% | 1.83 | 2022 −22.0% |
| 15% | hold | 9.7% | 15.8% | 0.67 | −30.9% | −10.2% | 42% | 17% | 1.75 | 2008 −17.9% |
| **20%** | **dev** | **20.3%** | 21.6% | 0.96 | **−35.4%** | −16.9% | 35% | 65% | 2.32 | 2022 −29.2% |
| **20%** | **hold** | **11.0%** | 20.5% | 0.61 | **−39.6%** | −13.5% | 42% | 33% | 2.27 | 2008 −23.9% |
| 25% | dev | 22.2% | 25.1% | 0.93 | −42.7% | −16.9% | 35% | 71% | 2.67 | 2022 −35.9% |
| 25% | hold | 13.5% | 24.1% | 0.65 | −44.4% | −16.0% | 45% | 33% | 2.66 | 2008 −25.8% |

### Comparisons

| | Period | CAGR | Sharpe | Max DD | 2008 / 2022 |
|---|---|---|---|---|---|
| SPY | dev | 13.6% | 0.83 | −33.7% | 2022 −18.2% |
| SPY | hold | 4.1% | 0.29 | −55.2% | 2008 −36.8% |
| QQQ | dev | 17.9% | 0.90 | −35.1% | 2022 −32.6% |
| QQQ | hold | 7.2% | 0.41 | −53.4% | 2008 −41.7% |
| SPY 2× daily | dev | 22.8% | 0.77 | −58.8% | 2022 −38.4% |
| SPY 2× daily | hold | 0.4% | 0.23 | −84.1% | 2008 −67.0% |

### Pre-registered checks for the 20% target

| Check | Result |
|---|---|
| Development CAGR ≥ 20% | 20.3% — pass |
| Holdout CAGR ≥ 10% | 11.0% — pass |
| Holdout max DD better than SPY | −39.6% vs −55.2% — pass |
| 2008 better than SPY | −23.9% vs −36.8% — pass |

## Reading

1. **About 20% a year is reachable only by taking about 20% volatility.** That means roughly 2.3× leverage on a diversified book.
   - In development, the price was a −35% drawdown and −29% in 2022.
   - In the holdout, which contains 2008, it was a −40% drawdown and an 11% CAGR.
2. **It is still a better way to take that risk than the obvious alternatives.**
   - Compared with QQQ at a similar level of risk, it had a higher CAGR in both periods (20.3% vs 17.9%; 11.0% vs 7.2%), and a smaller drawdown in the holdout (−40% vs −53%).
   - Compared with 2× SPY, it had a much smaller drawdown (−35% vs −59% in development; −40% vs −84% in the holdout).
3. **It does not deliver every year or every month.**
   - Only 65% of development years and 33% of holdout years reached 20%.
   - About 35–42% of months were losing months.
4. **Development numbers are optimistic.** The candidate itself was designed on 2010–2026 data. The holdout figure (about 11% at the 20% target) is the more honest expectation.

## Not tested here

- Execution vehicle: margin, futures or leveraged ETFs.
- Margin calls and taxes.
- Leverage is simulated with a 0.5%/yr spread over T-bill and 10 bp per leverage change.
