# KALMAN-RULES: results

- Run: GitHub Actions 48362565469 (A and B), repository insk1285/KALMAN.
- Protocol: PROTOCOL.md, frozen before the run. The first run's B job failed on an import path and was rerun with no change to any rule.

## Verdict: no combination beats buy-and-hold SPY after correcting for 56 trials (both markets rejected)

| Market | Reality Check p (dev) | Best dev combination | Holdout vol-matched excess vs SPY | p |
|---|---|---|---|---|
| A: SPY timing | 1.00 | rsi2_10 + tp_sl | +3.7%/yr | 0.17 |
| B: S&P 500 stocks | 0.99 | x200 + trail | −9.7%/yr | 0.95 |

SPY buy-and-hold excess Sharpe:
- A: 0.75 in development (2010–2026) and 0.29 in the holdout (1994–2009).
- B: 0.46 in development (2018–2022) and 1.13 in the holdout (2023–2026.08).

## What does hold up: relative lessons about entry and exit

### Mean Sharpe by exit rule (across 8 entries; A at 5 bp, B at 25 bp)

| Exit | A dev | A hold | B dev | B hold |
|---|---|---|---|---|
| trail (3×ATR trailing stop) | 0.33 | 0.23 | **0.22** | **0.27** |
| hold20 | 0.25 | 0.24 | 0.12 | 0.07 |
| tp_sl (+10% / −5%) | **0.41** | **0.25** | 0.19 | −0.15 |
| below50 | 0.31 | 0.20 | −0.28 | −0.08 |
| hold5 | 0.13 | 0.00 | −0.62 | −0.58 |
| rsi2_70 | 0.15 | 0.17 | −0.97 | −1.16 |
| sma5 | 0.06 | 0.07 | −1.91 | −2.19 |

### Mean Sharpe by entry rule (across 7 exits)

| Entry | A dev | A hold | B dev | B hold |
|---|---|---|---|---|
| **rsi2_10** | **0.49** | **0.61** | **−0.10** | **0.13** |
| g20_100 | 0.30 | 0.11 | −0.52 | −0.65 |
| x50 | 0.30 | −0.06 | −0.78 | −1.03 |
| g50_200 | 0.23 | 0.03 | −0.19 | −0.32 |
| rsi14_x50 | 0.21 | 0.16 | −0.67 | −0.86 |
| brk20 | 0.20 | 0.11 | −0.69 | −0.75 |
| rsi14_30 | 0.15 | 0.24 | −0.19 | −0.27 |
| x200 | −0.01 | 0.15 | −0.58 | −0.61 |

**Rank correlation of the 56 combinations' Sharpes between development and holdout:** A 0.48, B 0.73. Which rules work relatively better is fairly stable, even though none beats the market.

## Reading

1. **The exit matters more than the entry, especially in stocks.** Quick mean-reversion exits (sma5, rsi2_70, hold5) trade so often that 25 bp per side destroys them (Sharpe −0.6 to −2.2). Exits that let winners run (a trailing stop of 3×ATR, or a 20-day hold) were the only ones positive on average in both periods.
2. **RSI(2) < 10 above SMA200 is the most robust entry in both markets and both periods.** It is the best entry on average, and on SPY it is the top entry with every exit in the holdout.
3. **On SPY it is a defensive tool, not an alpha source.** The best combinations hold SPY only 15–60% of the time. They trail buy-and-hold in the 2010–2026 bull market (best 0.67 vs 0.75), and beat it in the 1994–2009 period, which contains two crashes (0.54–0.85 vs 0.29). That edge is not significant after the multiple-trial correction (p = 0.17).
4. **Moving-average crossovers (x50, x200, golden cross, g20_100) were the weakest entries.** In stocks they are negative with every exit.

## Limitations

- Survivorship bias in B (an upper bound).
- One fixed set of thresholds; nothing was tuned.
- For B, a single simulation spans 2018–2026, so positions open at the split are carried into the holdout.
