# E1 ETF blend: forward paper record

Follows the frozen `kalman_robust` candidate beside SPY and 60/40, USD 10,000 each. Rules and review
dates: [E1_PREREG.md](E1_PREREG.md). **No broker, no keys, no orders.**

- `etf_paper.py --state <dir>` records every finished US session since the last run. Weights come from
  `kalman_paper/weights.py`; the daily arithmetic is that of `kalman_trend_v1/strategy.backtest`, and a test
  compares the two.
- Schedule: `.github/workflows/kalman-etf.yml`, Tuesday to Saturday at 01:30 and 09:30 UTC.
- State: branch `kalman-etf-state`, folder `etf/` (`state.json`, `history.csv`, `decisions.csv`, `summary.json`).
  It holds account values and weights, no prices. The app reads `summary.json`.
- If data is missing, stale or suspicious, nothing is recorded, the run fails and the app shows the reason.

```
python -m unittest test_etf_paper
```
