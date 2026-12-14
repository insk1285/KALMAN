# kalman-paper-state (data branch, written by automation)

State of the frozen G137.1 prospective paper test, committed hourly by
`.github/workflows/kalman-forward.yml` (`research/kalman_forward/runner.py`).
Paper only: no exchange keys, no orders. Do not edit by hand.

- `kalman_paper_state.json`: view read by the KALMAN web app
- `g138_paper_bundle.json` (+ `.backup.json`): checksummed account bundle
- `post/{COIN}.csv`: completed hourly candles after the historical cutoff
- `grid_g143_capture_summary.json`, `runs.jsonl`: per-run audit trail
