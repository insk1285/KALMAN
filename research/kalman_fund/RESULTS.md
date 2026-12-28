# KALMAN-FUND results: growth / earnings / rate regimes (research only, no orders)

Run 52217887805, data to 2026-12-24, protocol frozen before the run (`PROTOCOL.md`).
FRED/ALFRED via the TaehoonServer key: GDPC1 (320 vintages), CP (211 vintages), DGS10.

## Verdict: nothing passes. The candidate and its 20% levered version stay as they are

| Test | Rule | Outcome |
|---|---|---|
| cand_fund (macro leg → growth/earnings/rates vote) | better Sharpe in 2010–19, 2020–26 and holdout, p < 0.10 | better 2010–19 only; worse 2020–26 and holdout; p = 0.10 → **fail** |
| cand_fund4 (both votes, 1/4 each) | same | worse in all three → **fail** |
| lev_cand_overlay (leverage ≤ 1x when ≤ 1 flag on) | smaller DD dev and holdout, holdout CAGR not lower, dev CAGR −1pp max | DD unchanged, CAGR lower in both → **fail** |
| lev_cand_fund (cand_fund at 20% vol target) | only meaningful if cand_fund passes | not meaningful |
| Reality check, 5 strategies vs SPY, vol-matched, dev | — | p = 0.084 |

## Performance (CAGR / Sharpe / max drawdown)

| | Dev 2010– | 2010–19 Sharpe | 2020–26 Sharpe | Holdout 2003-07–2009 |
|---|---|---|---|---|
| candidate | 10.2% / 1.09 / −18.8% | 1.24 | 0.95 | 9.0% / 0.98 / −16.5% |
| cand_fund | 10.9% / 1.09 / −18.4% | 1.24 | 0.94 | 7.9% / 0.85 / −20.3% |
| cand_fund4 | 10.7% / 1.08 / −19.7% | 1.21 | 0.94 | 8.1% / 0.85 / −20.7% |
| fund_vote alone (SPY/IEF) | 11.8% / 0.87 / −22.5% | 0.92 | 0.79 | 5.3% / 0.44 / −33.8% |
| SPY | 13.8% / 0.84 / −33.7% | 0.93 | 0.77 | 4.1% / 0.29 / −55.2% |
| lev_candidate (20% vol, avg 2.3x) | 20.3% / 0.96 / −35.4% | 1.17 | 0.71 | 11.0% / 0.61 / −39.6% |
| lev_cand_overlay | 18.5% / 0.92 / −35.4% | 1.16 | 0.59 | 8.0% / 0.49 / −39.6% |
| lev_cand_fund | 20.3% / 0.94 / −39.1% | 1.14 | 0.69 | 11.0% / 0.60 / −41.9% |

## Regime diagnostics (month-ends 2003–2026, next-month SPY)

| Flags on (G, E, R) | Months | SPY next month | SPY − IEF | Realized vol |
|---|---|---|---|---|
| 3 | 172 | +1.25% | +1.02% | 13% |
| 2 | 79 | −0.33% | −0.65% | 18% |
| 1 | 31 | +1.98% | +1.68% | 21% |
| 0 | 4 | +1.86% | +1.41% | 19% |

| Flag (diagnostic) | On: SPY − IEF | Off: SPY − IEF | Welch t |
|---|---|---|---|
| G: GDP YoY > 1% | +0.46% | +1.84% | −1.07 |
| E: profits YoY > 0 | +0.81% | −0.07% | 0.80 |
| R: 10y 6-month rise < 0.5pp | +0.77% | +0.13% | 0.99 |
| G direction (accelerating) | +0.76% | +0.50% | 0.40 |
| E direction (profits accelerating) | +1.19% | +0.03% | 1.82 |

- Worst cell: G+ E− R+ (growth fine, profits falling; 28 months) −1.6% a month.
- Best-known pattern again: when growth is already weak (G off), markets are near bottoms; the next month averaged +2.0% with 20%+ vol. Cutting risk there removes rebounds, the same lesson as kalman_regime.
- Profit acceleration (E direction) is the strongest single signal (t = 1.82) but it is a diagnostic, not pre-registered, and below t = 2 before any multiple-testing correction. It is a candidate for a separate pre-registered test, not a result.

## Data and point-in-time checks

- GDP first appears a median 29 days after quarter end (min 25); profits a median 60 days (min 53). The study reads each value only from the vintage in force at the decision date.
- DGS10: 1,369 of 6,746 observations (before ALFRED tracking, 2000–2005) use the 1-day assumed lag; revisions are negligible (kalman_v4data grade A).
- Latest flags (2026-12-24, preview, month not closed): GDP YoY +2.3% (on), profits YoY +23% (on), 10y +0.51pp in 6 months (off, just over the 0.5pp line).

## Interpretation used

Growth = US real GDP; quarterly earnings = NIPA corporate profits after tax (all US companies), because no free point-in-time S&P 500 EPS history exists; rates = 10-year Treasury.
