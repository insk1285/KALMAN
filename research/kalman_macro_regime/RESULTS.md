# Macro regime study: results (2026-12-23 KST)

Protocol `PROTOCOL.md` (SHA-256 `990f7021...`) was frozen before any return was computed.
Numbers: `results_macro.json`, `results_grid.json` (with input file hashes).

## Decision: no G4. No pause rule passes.

### Plain G2 ladder, 438 weekly starts 2018-05 to 2026-09, 90 days each
Mean **-0.43%** (a 3% deposit pays about 0.74%); 30% of starts lose; 5th percentile -17.2%; worst -42.0%;
55% beat the deposit. By coin: BTC -0.53%, ETH -1.60%, XRP +1.67%, SOL -2.49% (SOL from 2021-10).

| BTC regime at start | Starts | Mean | 5th pct | Losing |
|---|---:|---:|---:|---:|
| UP-HIGH | 88 | +2.26% | -8.6% | 19% |
| SIDE-HIGH | 44 | +1.12% | -9.7% | 25% |
| DOWN-HIGH | 53 | +1.02% | -12.8% | 23% |
| UP-LOW | 119 | +0.20% | -11.1% | 29% |
| SIDE-LOW | 42 | -0.77% | -18.2% | 24% |
| DOWN-LOW | 92 | **-5.23%** | -27.4% | 51% |

GA fails (p 0.55): DOWN-HIGH, expected to be the worst cell, was not. DOWN-LOW being worst is a
finding made after the fact, not a tested hypothesis.

| Pause new buys on | Days paused | Mean gain | Bootstrap p | Shift p | Halves | 5th pct | Verdict |
|---|---:|---:|---:|---:|---|---:|---|
| GB DOWN-HIGH (primary) | 14% | -0.19 pp | 0.62 | 0.74 | -0.70 / +0.32 | -15.8% | fail |
| GCa any DOWN | 34% | +1.21 pp | 0.040 | 0.099 | +1.68 / +0.74 | -7.5% | fail (needs < 0.0167) |
| GCb + hiking and rising expectations | 25% | +0.64 pp | 0.18 | 0.18 | +1.06 / +0.23 | -14.0% | fail |
| GCc + shrinking stablecoins | 34% | +0.43 pp | 0.097 | 0.34 | +0.47 / +0.39 | -12.5% | fail |

GCa is the only one worth remembering: gains on all four coins and in both halves, and a much smaller
tail loss. It still misses the pass mark and is not clearly better than pausing at random times.

### Rates and regimes
| Test | Result | Verdict |
|---|---|---|
| H1a DGS2 moves before the first change | 11 of 13 streaks | pass |
| H1b 63-session gap change vs next Nasdaq return | corr -0.17, p 0.022, n 392 | pass, weak |
| H2 effect fades with streak | Spearman 0.00, p 0.49 | fail |
| H3 fast cuts (>= 1pp in 126 sessions) | -0.6% vs +10.9% next 126 sessions, p 0.030 | pass; mostly 2001-02 and 2007-08 |
| H4 phases differ | p 0.48, BTC rank corr -0.7 | fail |
| M1 volatility label | 52% vs 47% next-30-day vol, p 0.045 | pass, weak |
| M2 trend label | UP +4.7% vs DOWN +1.0%, p 0.16 | fail |
| F1 stablecoin growth | corr -0.14, p 0.16 | fail |

Checks after the run (not used for any verdict): H1b keeps its sign in 1994-2009 (-0.14), 2010-2026
(-0.24) and without 2000-02 (-0.21). H3 reverses in 2009, 2020 and 2024-25. The volatility label pointed
the wrong way in 2020, 2022, 2023, 2024 and 2026, so it is descriptive at best.

## Limits
Survivorship (today's coins), one exchange, overlapping windows, few rate cycles, stablecoin data
without vintages, no tick rounding. FRED daily yields are lagged one calendar day, which is a few
hours after publication at best. Spot ETF flows were not tested. No parameter was changed after the run.

## Run
```
python -m unittest test_study
python fetch.py --data <dir outside the repo>
python study.py --data <dir> --part macro --out results_macro.json
python study.py --data <dir> --part grid --out results_grid.json
```
`kalman_grid_regime.pine` is the same ladder for TradingView (one start, one coin). On ETH from
2026-10-05 it gave 4 sells and -24.5%, matching an independent calculation.
