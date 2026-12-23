# Macro regime study: rate cycle, market regime, grid (pre-registered)

Frozen 2026-12-23 (KST), before any return was computed. `study.py` stores this file's SHA-256 and
refuses to run if it differs. Research only: no orders, no change to G1, G2, G3 or G137.1.

Known beforehand: the dates and sizes of Fed target changes, the latest rate levels, the earlier
KALMAN stock studies (stress predicts volatility, not direction), and G2's first nine live days.

## Data (public, no keys; raw files never enter the repository)
- FRED: DFEDTAR to 2008-12-15, then DFEDTARU (upper bound); DGS2; DFII10; NASDAQCOM. Start 1994,
  when the Fed began announcing changes.
- Upbit: BTC daily candles; BTC, ETH, XRP, SOL 10-minute candles, from listing to 2026-12-22.
- DefiLlama: total USD stablecoin supply (latest revised values; no vintages).
- Not tested: spot BTC ETF flows (history only from 2024).
- Every input is lagged one day: a decision on day t uses values dated t-1 or earlier.

## Rate cycle (direction, streak and duration, not level)
- Streak n: number of consecutive changes in the same direction. Also days since the streak began,
  days since the last change, cumulative change.
- Phase: HOLD if the last change is more than 180 days old; otherwise HIKE_EARLY (n<=3),
  HIKE_LATE (n>=4), CUT_EARLY (n<=3), CUT_LATE (n>=4).
- Priced-in gap: DGS2 minus target (midpoint = upper - 0.125 from 2008-12-16).
  Expectation change: gap change over 21 and 63 sessions.

## Market regime (from BTC daily closes)
- UP: close > SMA200 and SMA200 higher than 20 days earlier. DOWN: both reversed. Else SIDE.
- HIGH: 20-day realised volatility above its trailing 365-day median (at least 180 values). Else LOW.

## Tests
p-values: circular shifts of the label or signal against returns (at least 12 months or 26 weeks),
which keep the persistence of both. Nasdaq is sampled at month ends, BTC weekly (Mondays).

- H1a priced in: over first moves of a streak, |change in DGS2| in the 63 sessions before exceeds
  that in the 63 after, in at least 2/3 of them.
- H1b usable: 63-session gap change predicts the next 63-session Nasdaq return, two-sided p<0.05.
- H2 fading: Spearman correlation between streak n and |3-session Nasdaq return around the
  effective date| / trailing 63-session volatility is negative, one-sided permutation p<0.05.
- H3 fast cuts: in a cutting phase, months where the target fell >=1.00pp over 126 sessions have a
  lower next-126-session Nasdaq return than other cutting months, one-sided p<0.05.
- H4 phase: the five phases differ in next-63-session Nasdaq return (between-group variance,
  p<0.05) AND phase means rank the same way for BTC (Spearman > 0).
- M1 volatility: next-30-day BTC volatility is higher after HIGH than LOW, p<0.05.
- M2 direction: next-30-day BTC return is higher after UP than DOWN, p<0.05.
- F1 flow: 30-day stablecoin growth predicts the next-30-day BTC return, two-sided p<0.05. The
  reverse (past BTC return, next stablecoin growth) is reported beside it.

## Grid test (the decision)
G2 ladder per coin (10 steps of 3%, KRW 20,000 each, 0.05% fee, G2 fill model on 10-minute candles)
on KRW 250,000. A new ladder starts every Monday 00:00 UTC and is valued after 90 days. Prices are
not tick-rounded. A week's result is the mean over coins listed at that time.

- GA: 90-day return by regime at the start; DOWN-HIGH is lower than the rest, one-sided p<0.05.
- GB (primary): pause new buys on days labelled DOWN-HIGH; sells keep working. On resuming, a buy
  whose price is above the market fills at the candle open. Passes only if ALL hold:
  1. mean paired gain over plain G2 > 0, block bootstrap (26-week blocks) one-sided p<0.05;
  2. it beats the same pause pattern shifted in time, p<0.05 (skill, not just less exposure);
  3. gain > 0 in both halves of the sample;
  4. 5th-percentile 90-day return improves;
  5. gain > 0 for at least 3 of 4 coins.
- GC (secondary, p<0.0167 in 1 and 2): pause on (a) any DOWN; (b) DOWN-HIGH or [hiking phase and
  63-session gap change > 0]; (c) DOWN-HIGH or 30-day stablecoin growth < 0. Macro adds value only
  if (b) or (c) passes and also beats GB's mean gain.

## Decision
- M1 passes: the regime may be shown in the app as information.
- GB or GC passes: propose a separate paper account G4. Otherwise no G4.
- Rates: context only, whatever the result, because there are few independent cycles.

## Known limits
Few rate cycles in the crypto era; today's coins (survivorship); overlapping windows; one exchange;
many tests, so a single secondary pass is weak evidence. No parameter is changed after the run.
