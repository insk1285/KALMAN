# G2 — fixed-ladder grid, live paper test (pre-registered)

Frozen: 2026-12-14 (KST), before any backtest of these rules. The rules are mirrored in
`grid_paper.py` (`RULES`); their SHA-256 digest is stored in the paper state and the engine
refuses to run if they change. A changed rule means a new account, never an edit.

Paper only: no exchange keys, no orders.

## What a grid is here
Price steps are fixed in advance. A limit buy rests at every step below the starting price; each
filled step gets a limit sell one step higher; when that sells, the buy at that step is placed again.

## Rules
- Coins: BTC, ETH, XRP, SOL.
- Anchor: each coin's mid price at the engine's first run. Never moved afterwards.
- Steps: anchor × (1 − 0.03·k) for k = 1…10 (−3% … −30%). Buy prices are rounded down to the
  coin's tick, sell prices up.
- Each step: ₩20,000 limit buy (Upbit fee 0.05% on top). When filled, a limit sell for the same
  quantity at the step above (step 1 sells at the anchor).
- No stop loss, no re-anchoring, no trend filter. Below −30% the filled steps are simply held.
- Account G2-GRID: ₩1,000,000 (4 coins × 10 steps × ₩20,000 = ₩800,000 at most in use).

## Fill model
- Only completed 10-minute candles are used, in time order, per coin.
- A resting buy fills at its limit price when a candle that starts after the order was placed
  trades strictly below it (low < price). A resting sell fills when high > price.
- An order placed in a candle (at its close) can only fill from the next candle on, so a buy and
  its sell never both fill in the same candle.
- Several steps can fill in one candle.
- If the account's cash is short, the buy is recorded as rejected and stays resting.

## Known limits
- Candle extremes do not show the queue; strictly-through is the only queue proxy.
- Runs are scheduled every 30 minutes; missed runs are caught up from the candle history.

## Evaluation (decided now)
After 90 days: equity against ₩1,000,000 in a 3% deposit over the same days, completed round
trips, and inventory held below the ladder. Compared side by side with G1.
