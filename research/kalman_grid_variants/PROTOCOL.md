# Grid variants: pre-bought half and 2% steps against G2 (pre-registered)

Frozen 2026-12-23 (KST), before any variant was simulated. `compare.py` refuses to run if this file
changes. Research only: no orders, and G1, G2, G3 and G137.1 stay as they are.

Known beforehand: G2's own results on the same 438 starts (mean -0.43%, 5th percentile -17.2%) and
that G2 uses about 4% of its cash on average in its first nine live days.

## Variants (KRW 250,000 per coin, at most KRW 200,000 plus fees in use, 0.05% fee)
| Name | Steps | Range from start price | At the start |
|---|---|---|---|
| G2 | 10 x 20,000 at 3% | -30% to 0% | nothing bought |
| HALF | 10 x 20,000 at 3% | -15% to +15% | the 5 upper steps are bought at the open + 0.05% |
| N10 | 10 x 20,000 at 2% | -20% to 0% | nothing bought |
| N15 | 15 x 13,333.33 at 2% | -30% to 0% | nothing bought |

A step buys at its lower price and sells at its upper price, then repeats. HALF's pre-bought steps
sell at +3%, +6%, ... +15% and are bought again one step lower. No stop loss, no re-anchoring.

## Data and method
The candle files, coins, weekly starts, 90-day horizon and fill model of `kalman_macro_regime`
(same SHA-256). The G2 column must reproduce that study's numbers. A week's result is the mean over
the coins listed at that time. p-values: 26-week block bootstrap of the paired difference to G2.

## A variant passes only if ALL hold
1. mean gain over G2 > 0 with one-sided p < 0.0167 (three variants);
2. gain > 0 in both halves of the sample;
3. 5th-percentile 90-day return is not lower than G2's;
4. gain > 0 for at least 3 of 4 coins;
5. mean 90-day return above a 3% deposit (0.74%).

A pass means proposing a separate paper account G4. Otherwise nothing changes.

## Reported, not judged
Average share of the account in coins, share of time holding, results by what the coin did over the
90 days (below -10%, between, above +10%), and holding KRW 200,000 of the coin throughout. More coin
exposure alone raises returns in rising markets, so a gain is compared with the exposure it took.

## Known limits
Today's coins, one exchange, overlapping windows, no tick rounding, no order queue. In 2017-2026 these
coins rose strongly, which favours variants that hold more. No parameter is changed after the run.
