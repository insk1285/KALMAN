# Trailing grid: results (2026-12-26 KST)

Protocol `PROTOCOL.md` (SHA-256 `3b3afa80...`) was frozen before any trailing variant was simulated.
438 weekly starts, 90 days each, mean over BTC, ETH, XRP and SOL. Numbers in `results.json`. The G2
column reproduces `kalman_macro_regime`.

## Decision: neither variant passes, no G4

| | G2 | T3 (moves at +3%) | T6 (moves at +6%) |
|---|---:|---:|---:|
| Mean 90-day return | -0.43% | +0.38% | +0.34% |
| Median | +1.32% | +3.85% | +3.68% |
| 5th percentile | **-17.2%** | -22.4% | -21.5% |
| Worst | -42.0% | -43.3% | -43.5% |
| Losing starts | 30% | 39% | 38% |
| Average share in coins | 16% | 30% | 28% |
| Time holding, per coin | 45% | 85% | 80% |
| Sells per coin | 18 | 37 | 36 |
| Ladder moves per coin | 0 | 8.8 | 4.7 |

| Pass mark | T3 | T6 |
|---|---|---|
| Gain over G2, p < 0.025 | +0.81 pp, p 0.28: **fail** | +0.77 pp, p 0.27: **fail** |
| Gain in both halves | +0.27, +1.36: pass | +0.27, +1.27: pass |
| 5th percentile not lower | **fail** | **fail** |
| Better for 3 of 4 coins | 4 of 4: pass | 4 of 4: pass |
| Mean above a 3% deposit (0.74%) | **fail** | **fail** |

By what the coin did over the 90 days:

| Coin move | G2 | T3 | T6 |
|---|---:|---:|---:|
| below -10% | -7.4% | -12.6% | -11.8% |
| within 10% | +5.7% | +3.3% | +3.3% |
| above +10% | +2.5% | +10.5% | +9.7% |

- Trailing does what it was meant to do: it trades about twice as often and takes part in rises.
- It pays for that in falls, because the ladder has moved up before the price drops.
- It is also worse when the price ends near where it began: after a rise and return, G2 holds nothing
  while the trailing ladder holds steps bought higher up.
- The mean gain is positive in every coin and both halves but well within chance, and it comes with
  nearly twice the share in coins.

## Limits
See PROTOCOL.md. This is the third set of variants on the same 438 starts. No parameter was changed
after the run.

## Run
```
python -m unittest test_trail
python trail.py --data <dir written by ../kalman_macro_regime/fetch.py> --out results.json
```
