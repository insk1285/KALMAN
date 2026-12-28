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

---

# Amendment 1 results: + money supply (M2), level and direction for all four, with weights

Run 52221581777, data to 2026-12-24. Two bugs were found and fixed before this run (commits on main):
- M2 vintages had a restored value overlapping an interim vintage. Fixed: the latest vintage wins. The 3-flag results above are unchanged by this fix.
- The first learned-weight run had NaN weights, so it fell back to 100% SPY. Fixed: months with no IEF outcome are dropped and NaN flags count as missing. That run is discarded.

M2SL: 948 vintages; first published a median 14 days after month end.

## Verdict: still nothing passes the pre-registered rules. The candidate stays

| Signal set | cand_fund: Sharpe better in 2010–19 / 2020–26 / holdout | paired p | Overlay rule | Result |
|---|---|---|---|---|
| 3flags (G, E, R) | yes / no / no | 0.10 | fail | fail |
| 4flags (+M2 direction) | yes / no / no | 0.14 | fail | fail |
| 8eq (8 signals, equal weight) | yes / no / no | 0.45 | DD better in dev only | fail |
| 8learned (8 signals, learned weights) | **yes / yes / yes** | 0.53 | DD better in both, but CAGR lower | fail |

Reality check of all 20 challengers vs SPY, vol-matched: p = 0.12.

## Closest misses (8learned)

| | Dev CAGR / Sharpe / MDD | 2010–19 Sharpe | 2020–26 Sharpe | Holdout CAGR / Sharpe / MDD |
|---|---|---|---|---|
| candidate | 10.2% / 1.09 / −18.8% | 1.24 | 0.95 | 9.0% / 0.98 / −16.5% |
| cand_fund (8learned) | 10.3% / 1.13 / −16.7% | 1.27 | 1.03 | 8.3% / 1.01 / −13.0% |
| lev_candidate (20% vol) | 20.3% / 0.96 / −35.4% | 1.17 | 0.71 | 11.0% / 0.61 / −39.6% |
| lev overlay (8learned score ≤ 1/3 → 1x) | 17.6% / 0.94 / −30.2% | 1.03 | 0.83 | 10.9% / 0.67 / **−21.5%** |

- **cand_fund (8learned):** Sharpe is a little higher in every period, but only because volatility is lower. The average monthly return is the same (p = 0.53), so it is not a real improvement in return.
- **Leverage overlay:** it nearly halved the holdout drawdown (−40% to −21%) and improved 2020–26. But it cost 2.7pp of CAGR in dev, mostly in 2010–19, and holdout CAGR was 0.1pp lower, so it fails the rule as written. It is the most promising risk-control result so far, not a return enhancer.

## Learned weights (ridge, point-in-time; effect of each flag on next-month SPY − IEF)

| Signal | 2009-08 | 2017-08 | 2026-12 (latest) |
|---|---|---|---|
| G level (GDP YoY > 1%) | −0.61% | −0.98% | −1.69% |
| G direction | −0.42% | +0.20% | +0.27% |
| E level (profits YoY > 0) | +1.43% | +1.17% | +1.22% |
| E direction (profits accelerating) | +1.51% | +1.07% | +0.83% |
| R level (10y ≤ 3-year mean) | +0.19% | +0.56% | +0.22% |
| R direction (10y not rising) | +1.38% | +0.83% | +0.80% |
| M level (M2 YoY > 5%) | −0.78% | −0.53% | −0.63% |
| M direction (M2 growth accelerating) | +1.28% | +0.57% | +0.63% |

- The weights are stable since 2009. Direction beats level for money and rates, and both count for profits.
- Growth level has a **negative** weight. Weak GDP has tended to come near market bottoms, the same rebound effect seen before.
- High M2 growth (level) is also negative. It mostly happens in crises (2001, 2008, 2020).
- E direction was already seen in the 3-flag run (t = 1.82), so its weight is partly in-sample.

## Single-signal diagnostics, 2003–2026 (next-month SPY − IEF, on vs off)

| Signal | On | Off | t |
|---|---|---|---|
| E direction | +1.19% | +0.03% | 1.82 |
| M direction | +0.98% | +0.21% | 1.22 |
| R direction | +1.00% | +0.27% | 1.16 |
| R (rise < 0.5pp) | +0.77% | +0.13% | 0.99 |
| E level | +0.81% | −0.07% | 0.80 |
| R level | +0.80% | +0.48% | 0.51 |
| G direction | +0.76% | +0.50% | 0.40 |
| M level | +0.47% | +0.90% | −0.71 |
| G level | +0.46% | +1.84% | −1.07 |

## Latest (2026-12-24 preview, month not closed)

- GDP YoY +2.3%, accelerating; profits YoY +23%, slowing.
- 10y yield +0.66pp above its 3-year mean, +0.51pp in 6 months.
- M2 YoY +6.2%, accelerating.
- Equal 8-signal score 5/8. Learned score gives a 45% SPY share, slightly defensive, because profits are slowing and rates are rising.
