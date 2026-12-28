# KALMAN-FUND — growth, corporate earnings and interest-rate regimes

Frozen 2026-12-28 KST, before any run. Research only, free data, no orders.

## Request and interpretation

Kim: "성장률, 분기 이익과, 이율은 regime 평가에 넣어야 할 것 같고 그에 따라 백테스트도 들어가야 함".

| Word | Used as | Source (free) | Why |
|---|---|---|---|
| 성장률 (growth) | US real GDP, year-over-year | FRED/ALFRED `GDPC1`, every vintage | the standard growth measure with full release history |
| 분기 이익 (quarterly earnings) | US corporate profits after tax (NIPA), year-over-year | FRED/ALFRED `CP`, every vintage | the only free *point-in-time* quarterly earnings series for the whole US market. S&P 500 EPS history is free only as revised data (e.g. Shiller), which would leak the future, so it is not used |
| 이율 (rates) | 10-year Treasury yield, 6-month change | FRED/ALFRED `DGS10` | grade A in kalman_v4data |

If "성장률" meant earnings growth, that is covered by the earnings flag, which is itself a growth rate.

## Point-in-time rule

- At each decision date d, GDP and profits are read from the **vintage in force at d** (the ALFRED row whose real-time interval covers d). Growth is computed inside that one vintage, so a base-year or benchmark revision never mixes two vintages.
- This automatically respects release lags: GDP advance ~30 days after quarter end, profits first appear with the second estimate (~60 days; Q4 ~90 days).
- If no vintage covers d, the flag is missing and the vote counts only the flags that exist.
- DGS10 uses first-release values from their public date (kalman_v4data rule, 1-day floor).

## Flags (risk-on = True), fixed now

- **G**: real GDP YoY of the latest quarter in the vintage > 1.0% (stall-speed line).
- **E**: corporate profits YoY of the latest quarter in the vintage > 0.
- **R**: DGS10 change over the last 126 public observations < +0.50 pp (no sharp rate rise).

Diagnostics only (not traded): G and E in direction form (YoY this quarter ≥ YoY one quarter earlier).

## Strategies (5, fixed now)

1. `fund_vote`: SPY share = (# flags on) / (# flags available), rest IEF. Monthly.
2. `cand_fund`: the candidate with its macro leg (curve/credit/VIX vote) replaced by `fund_vote`.
3. `cand_fund4`: 1/4 trend, 1/4 old macro, 1/4 `fund_vote`, 1/4 risk parity.
4. `lev_cand_overlay`: the 20% vol-target levered candidate (kalman_target rule), but leverage is capped at 1.0 in months where ≤ 1 of the 3 flags is on.
5. `lev_cand_fund`: `cand_fund` levered with the same 20% vol-target rule.

Reference: the candidate (robust BASE) and its 20% levered version, SPY.

All use the existing simulator: decided at month-end close, traded next close, 10 bp, T-bill on cash; leverage as in kalman_target (cap 3x, T-bill + 0.5% on borrowing, 10 bp per leverage change).

## Periods

- Development: 2010-01 to latest. Holdout: 2003-07 to 2009-12.

## Decision rules

- **Replacing the macro leg (2 or 3 vs candidate):** Sharpe higher in 2010–19, 2020–26 **and** holdout, and one-sided paired block-bootstrap p < 0.10 on dev monthly differences.
- **Regime overlay on leverage (4 vs levered candidate):** max drawdown smaller in both dev and holdout, holdout CAGR not lower, dev CAGR at most 1 pp lower.
- **Levered challenger (5 vs levered candidate):** only meaningful if 2 passes.
- Vol-matched White reality check of all 5 vs SPY on dev, reported.

## Diagnostics

- Next-month SPY return, SPY − IEF and SPY realized vol by each flag and by number of flags on (0–3), 2003–latest.
- Share of months in each of the 8 (G, E, R) cells.
- Release-lag audit: median days from quarter end to first vintage for GDPC1 and CP.
