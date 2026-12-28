# KALMAN forward paper runner (G137.1, paper only)

Hourly automation of the frozen G137.1 prospective paper test. **No exchange keys, no orders.**

| Item | Value |
|---|---|
| Decision engine | `research/kalman_crypto/scripts/grid_g144_recovery.py --capture` (unchanged) |
| Protocol | `research/kalman_crypto/models/grid_g137_protocol.json` (G137.1, unchanged) |
| Schedule | `.github/workflows/kalman-forward.yml`, every 30 min at :12 and :42 UTC (re-runs within an hour score nothing new; each run adds an order-book snapshot) |
| State | branch `kalman-paper-state`: paper bundle (+backup), post-cutoff candles, capture summary, `kalman_paper_state.json`, `runs.jsonl` |
| App | reads `kalman_paper_state.json` from that branch (raw.githubusercontent.com), falls back to Drive, then the bundled initial state |

## What one run does

1. **Historical base.** Rebuilds the 17 base candle files (`{coin}_60m_465d.csv` / `{coin}_order_external_60m.csv`, 2025-09-04 → 2026-12-13 07:00 UTC) from Upbit public candles and accepts each file only if its SHA-256 equals `research/kalman_crypto/docs/data_manifest.csv` byte for byte (the originals used CRLF line endings). Verified files are cached by Actions, keyed on the manifest hash.
2. **Workspace.** `prepare_workspace.py` stages scripts, models and evidence into a fresh `.work-forward`; the saved bundle and post-cutoff candles are restored from the state branch.
3. **Tests.** `grid_g138_forward.py --test` and `grid_g144_recovery.py --test` must pass.
4. **Capture.** The G144 wrapper verifies the frozen code and model hashes, recovers candles with exclusive cursors, rejects gaps, overlap conflicts and no-trade hours (no synthetic candles), and advances all five accounts only together.
5. **Persist + export.** State is committed to `kalman-paper-state`; `kalman_paper_state.json` is the app's view (accounts, open lots, last 100 ledger events, scored hours).

## Order-book diagnostics (`books.py`)

Each hourly run also snapshots the 17 Upbit order books (30 levels) in a separate, non-blocking step that never reads or writes the paper ledger. Per coin it stores spread, depth within ±0.5/1/2% of mid, and walk-the-book slippage for ₩6k / ₩12k / ₩144k (24-unit coin cap) / ₩1M, both vs mid and vs best bid, in `books/YYYY-MM-DD.csv`; `books/summary.json` holds rolling medians/p90 and the share of snapshots worse than the engine's assumptions (time exit 5 bp, strict cross 15 bp). It is evidence for a future execution review, not an input to G137.1; calm-market snapshots alone do not justify changing the engine.

## G1 live-book paper (`live_paper.py`)

A second, separate paper strategy pre-registered in [G1_PREREG.md](G1_PREREG.md): buy a coin that falls about 8% in 24h while the rest of the market is calm, on a 2% grid, with two ₩1,000,000 accounts (8% limit sell or 72h hold). Unlike G137.1 it fills against the live Upbit order book at each run and keeps a brokerage-style history in `live/orders.csv` (`live/summary.json` for the app). It never touches the G137.1 ledger; the rules digest is stored in the state and a rules change stops the engine.

## G2 fixed-ladder grid (`grid_paper.py`)

Pre-registered in [G2_PREREG.md](G2_PREREG.md): BTC, ETH, XRP and SOL, ten limit-buy steps every 3% below each coin's price at the first run (₩20,000 each), every filled step sold one step higher and then bought again. Fills come from completed 10-minute candles in time order, strictly through the price; missed runs are caught up from the candle history. History in `grid2/orders.csv`, app view in `grid2/summary.json`, account value per run in `grid2/equity.csv` (reporting only, for the app's peak and drawdown). Account G2-GRID, ₩1,000,000. Separate from G137.1 and G1.

## G3 wide fixed-ladder grid (`grid_paper.py --grid g3`)

Pre-registered in [G3_PREREG.md](G3_PREREG.md): the G2 engine and rules on G1's 17 coins with ₩6,000 per step. Account G3-WIDE, ₩1,200,000. Files in `grid3/`, separate from every other ledger.

## Daily market regime (`regime.py`)

Information only: no strategy reads it. One row per UTC day since 2026-12-14 in `regime/history.csv` (app view in `regime/summary.json`): BTC trend (200-day average and its slope), Fed streak, time and cumulative change, and the 2-year yield minus the target. Definitions are those of [the macro regime study](../kalman_macro_regime/PROTOCOL.md), where no pause rule built on them passed. Each day uses values dated the day before or earlier, and recorded rows are not rewritten. Sources: Upbit, New York Fed, US Treasury (no keys).

## Deviation from the research notes (recorded, not a strategy change)

`grid_g137_protocol.json` (`prospective_note`) and `docs/G143_G146.md` describe the capture as **manual** with **no scheduled process**. This runner schedules that same capture hourly. The decision rules, model, dependency hashes, evaluation start (2026-12-13 15:00 UTC), cost model and fail-closed data checks are identical; only the trigger changes from a person to a scheduler. Automated capture does not let anyone see outcomes before rules are fixed, because no rule is chosen here. Hours missed by a delayed or failed run are recovered on the next run (bounded to 20 pages per asset), exactly as a late manual capture would be.

If a run fails (data gap, Upbit outage, hash mismatch) **no account advances**; the app then shows the last committed state and an alert once it is more than 3 hours old.

## Local run

    python research/kalman_forward/runner.py --state <empty-or-existing-state-dir>

Requires Python 3.11+, `numpy`, `requests` (see `research/kalman_crypto/requirements.txt`).
