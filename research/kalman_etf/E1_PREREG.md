# E1: ETF blend, forward paper record (pre-registered)

Frozen 2026-12-26 (KST), before the first record. The rules are mirrored in `etf_paper.py` (`RULES`);
their SHA-256 digest is stored in the state and the recorder refuses to run if they change. A changed
rule means a new account, never an edit. Paper only: no broker, no keys, no orders.

## Accounts, USD 10,000 each
| Account | Holding |
|---|---|
| E1-BLEND | the frozen candidate of `kalman_robust` (`BASE`): 1/3 Kalman trend, 1/3 macro vote, 1/3 risk parity over SPY, QQQ, TLT, IEF, GLD and T-bill cash; no leverage |
| B-SPY | SPY, bought once and held |
| B-6040 | 60% SPY, 40% IEF, reset monthly |

## Rules
- Weights are decided at the last close of a month and traded at the next session's close, as in the
  backtest. E1-BLEND and B-6040 trade on the same days.
- First trade: the close of the first US session that opens after the recorder's first run, for all
  three accounts. E1-BLEND starts with the latest month-end decision.
- Cost: 0.10% of the traded amount, for all accounts. Cash earns the 13-week T-bill rate of the day before.
- Dividends are included (vendor-adjusted closes). Prices are not stored, only account values and weights.
- A session is recorded once it is over (after 00:00 UTC). Recorded days and decisions are not rewritten.
- Missing, stale or suspicious data (a one-day move above 25%) stops all three accounts together.
  Missed sessions are caught up on the next run.

## Review (decided now)
- 2027-12-31, after about 12 monthly decisions: operations only. One year cannot show an edge.
- 2029-12-31, after about 36: E1 is kept only if its Sharpe ratio is above both B-SPY and B-6040 and its
  maximum drawdown is smaller than B-SPY's.
- At any time: a drawdown beyond -25% (backtest worst -18.8%) is reported as outside what the backtest showed.

## Known limits
- The candidate was designed on 2010-2026 data and could not be told apart from 60/40 there
  (Sharpe difference, 90% interval -0.04 to 0.33).
- US dollars. Exchange rate, Korean taxes, fund availability and whole-share rounding are ignored.
- Free Yahoo data. A late vendor correction to a recorded day is not applied.
