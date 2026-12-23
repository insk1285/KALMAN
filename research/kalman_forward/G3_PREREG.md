# G3 — wide fixed-ladder grid, live paper test (pre-registered)

Frozen: 2026-12-23 (KST), before any backtest of these rules. The rules are mirrored in
`grid_paper.py` (`RULES_G3`); their SHA-256 digest is stored in the paper state and the engine
refuses to run if they change. A changed rule means a new account, never an edit.

Paper only: no exchange keys, no orders.

## Question
Does spreading the same kind of grid over more coins, with smaller steps in won, beat G2?

## Rules
Identical to [G2](G2_PREREG.md) (anchor, 3% x 10 steps, sell one step up, no stop loss, no
re-anchoring, same fill model) except:
- Coins: the 17 coins of G1 (`live_paper.COINS`).
- Each step: 6,000 KRW (Upbit's minimum order is 5,000 KRW).
- Account G3-WIDE: 1,200,000 KRW. 17 x 10 steps x 6,000 KRW plus fees is 1,020,510 KRW, so cash
  can never run short and the order in which coins are processed cannot matter.

## Known at registration
- G2 had run since 2026-12-14 with 13 completed round trips and +0.80%. G3 was proposed on
  2026-12-14, before any G2 fill, and was not tuned to that result.
- G3 starts later than G2, at different anchors. Any comparison uses only the days both ran.

## Known limits
- As G2: candle extremes do not show the queue. In thin coins a price can trade through a step
  without a real order having filled, so G3 can look better than it would be live.
- Coins fall together: in a market-wide drop most ladders fill at once.

## Evaluation (decided now)
After 90 days: equity against 1,200,000 KRW in a 3% deposit over the same days, completed round
trips, and inventory held below the ladder. Return on starting cash and on the most cash in use,
side by side with G2 over the shared days.
