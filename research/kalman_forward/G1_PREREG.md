# G1 — single-coin drop grid, live-book paper test (pre-registered)

Frozen: 2026-12-14 (KST), before any backtest of these rules. Results count only from the first
scheduled run after this file is merged to `main`. The rules below are mirrored in
`live_paper.py` (`RULES`); their SHA-256 digest is stored in the paper state and the engine refuses
to run if the code's rules no longer match. A changed rule means a new account, never an edit.

Paper only: no exchange keys, no orders. Every fill is simulated against the public Upbit order book
or public candles at the moment of the run, and recorded like a brokerage order history.

## Hypothesis
When one coin falls hard while the rest of the market is calm, part of the drop reverts within
72 hours. This fires far more often than the market-wide crash trigger of G137.1 and is meant to
complement it, not replace it.

## Universe and exclusions
- The 17 coins of G137.1.
- Skip a coin at decision time if Upbit flags it (`market_event.warning` or any `caution` flag),
  or if its current spread is wider than 40 bp.

## Trigger (latest completed hourly candle, every run)
- coin 24h log return ≤ ln(0.92)  (about −8%)
- and coin 24h log return > ln(0.75)  (larger collapses are excluded as likely news events)
- and median 24h log return of the other 16 coins > ln(0.97)  (market calm; else G137.1's domain)

## Buying (grid)
- A trigger opens an episode for the coin, active for 24h from the last triggering hour
  (a new trigger extends it).
- First unit: market buy at once. Further units: market buy when the best ask is ≤ 98% of the
  previous fill price (2% grid, as in G137.1). At most 5 units per coin per episode.
- Unit = ₩20,000 market buy; Upbit fee 0.05% charged on top.
- Market buys walk the live ask book; the recorded price is the volume-weighted fill.
- No buy if the account's cash is short; the skip is recorded.

## Accounts (same buy signals, separate cash, ₩1,000,000 each)
- **G1-T8**: each lot gets a limit sell at fill price × 1.08, rounded up to the coin's tick.
  It fills when a 10-minute candle that starts after the order was placed trades strictly above the
  target (touching the target is not a fill), or when the best bid at a run is at or above it.
  Lots still open after 72h are sold at market (walking the bid book).
- **G1-H72**: no target. Each lot is sold at market at the first run 72h or more after its buy.

## Known limits (recorded, not fixed by tuning)
- Runs every 30 minutes on GitHub Actions, which can skip or delay runs; decisions use the time
  each run actually happened.
- Both accounts take the same book: a real second order would walk deeper.
- Limit fills use candles, not the queue; strict-above is the only queue proxy.

## Evaluation (decided now)
After at least 20 episodes or 90 days, whichever comes later: compare each account with ₩1,000,000
in a 3% deposit over the same days; report results with and without the top 3 episodes.
