# Grid variants: results (2026-12-23 KST)

Protocol `PROTOCOL.md` (SHA-256 `9c768718...`) was frozen before any variant was simulated. 438 weekly
starts, 2018-05 to 2026-09, 90 days each, mean over BTC, ETH, XRP and SOL. Numbers in `results.json`.
The G2 column reproduces `kalman_macro_regime`.

## Decision: no variant passes, no G4

| | G2 | HALF (half pre-bought) | N10 (2%, to -20%) | N15 (2%, to -30%) |
|---|---:|---:|---:|---:|
| Mean 90-day return | **-0.43%** | -0.69% | -1.02% | -0.57% |
| Median | +1.32% | +4.86% | +1.19% | +1.24% |
| 5th percentile | -17.2% | **-25.4%** | -20.0% | -16.8% |
| Worst | -42.0% | -48.3% | -44.6% | -42.1% |
| Losing starts | 30% | 38% | 33% | 30% |
| Average share in coins | 16% | 33% | 20% | 16% |
| Time holding, per coin | 45% | 71% | 47% | 47% |
| Sells per coin | 18 | 26 | 32 | 41 |
| Mean gain over G2 (p) | | -0.26 pp (0.70) | -0.60 pp (0.99) | -0.14 pp (1.00) |
| Coins better than G2 | | 0 of 4 | 0 of 4 | 0 of 4 |

By what the coin did over the 90 days:

| Coin move | Share | G2 | HALF | N10 | N15 |
|---|---:|---:|---:|---:|---:|
| below -10% | 38% | -7.4% | -15.9% | -10.5% | -7.6% |
| within 10% | 22% | +5.7% | +8.2% | +7.0% | +5.5% |
| above +10% | 41% | +2.5% | +8.2% | +3.2% | +2.4% |

- HALF does hold twice as much and earns more in flat and rising markets, but loses twice as much in
  falls. The two cancel out.
- 2% steps sell about twice as often without earning more: each round trip gains less and pays the same
  fee rate.
- Holding KRW 200,000 of the coin throughout had a mean of +13.3% but a median of +2.7%, 47% losing
  starts and a 5th percentile of -32%. The mean comes from a few very strong periods in coins that are
  still listed today, so it is context, not a recommendation.

## Limits
See PROTOCOL.md. HALF also has a different range (-15% to +15%), so its result mixes pre-buying with the
range. No parameter was changed after the run.

## Run
```
python -m unittest test_compare
python compare.py --data <dir written by ../kalman_macro_regime/fetch.py> --out results.json
```
