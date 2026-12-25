# Trailing grid: move the ladder up with the price, against G2 (pre-registered)

Frozen 2026-12-26 (KST), before any trailing variant was simulated. `trail.py` refuses to run if this
file changes. Research only: no orders, and G1, G2, G3 and G137.1 stay as they are.

Reason: G2's ladder lies wholly below its start price, so after a rise it stops trading. On 2026-12-25
its four coins stood 4-6% above their start prices and it held nothing.

Known beforehand: G2's results on these 438 starts (mean -0.43%, 5th percentile -17.2%), and that the
half pre-bought and 2% grids failed on them (`kalman_grid_variants`). The same history is used again,
so a pass here is weaker evidence than the p-value suggests.

## Variants (KRW 250,000 per coin, 10 steps x 20,000 at 3%, 0.05% fee, as G2)
| Name | Move rule |
|---|---|
| G2 | the ladder never moves |
| T3 | when a 10-minute close is at least 3% above the anchor and nothing is held, that close is the new anchor |
| T6 | the same at 6% |

A move cancels the ten buy orders and places ten new ones 3%, 6%, ... 30% below the new anchor. They
can fill from the next candle on. The ladder never moves down and never moves while a step is held.
Order size stays 20,000. No stop loss.

## Data and method
The candle files, coins, weekly starts, 90-day horizon and fill model of `kalman_macro_regime`
(same SHA-256). The G2 column must reproduce that study's numbers. A week's result is the mean over
the coins listed at that time. p-values: 26-week block bootstrap of the paired difference to G2.

## A variant passes only if ALL hold
1. mean gain over G2 > 0 with one-sided p < 0.025 (two variants);
2. gain > 0 in both halves of the sample;
3. 5th-percentile 90-day return is not lower than G2's;
4. gain > 0 for at least 3 of 4 coins;
5. mean 90-day return above a 3% deposit (0.74%).

A pass means proposing a separate paper account G4. Otherwise nothing changes.

## Reported, not judged
Average share in coins, share of time holding, sells, ladder moves, and results by what the coin did
over the 90 days (below -10%, between, above +10%).

## Known limits
Today's coins, one exchange, overlapping windows, no tick rounding, no order queue. No parameter is
changed after the run.
