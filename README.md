# KALMAN — free-data quant research (research only)

Moved from kimtk94/Codex (draft PR #1402, branch strategy/kalman-trend-v1) on 2026-12-10. The file contents are unchanged except for the workflow triggers.

**Scope**
- Research only, on free historical data: no orders, no broker or gateway, no live systems.
- Raw vendor data is never committed.

| Folder | Study |
|---|---|
| research/kalman_trend_v1 | Kalman trend core (strategy.py, backtest, walk-forward) |
| research/kalman_universe | point-in-time universe audit |
| research/kalman_shortterm | short-term ranking (rejected) |
| research/kalman_zoo | 38-strategy comparison |
| research/kalman_regime, kalman_volregime | regime and volatility-regime studies |
| research/kalman_macro_regime | rate cycle, BTC regime and G2 grid pause rules (all pause rules rejected), TradingView script |
| research/kalman_grid_variants | half pre-bought and 2% step grids against G2 (all rejected) |
| research/kalman_grid_trailing | grid that moves up with the price against G2 (rejected) |
| research/kalman_v4data, kalman_v4 | FRED/ALFRED vintage data and macro/technical signals (needs FRED_API_KEY) |
| research/kalman_robust | candidate robustness study |
| research/kalman_x | KALMAN-X batches 1–4 (all modules rejected) |
| research/kalman_paper | monthly paper-weight table for the frozen candidate |
| research/kalman_etf | E1: daily forward paper record of the frozen candidate beside SPY and 60/40 |

**Workflows**
- Most workflows run on pushes to `main` that touch their folder. The paper-weight table can also be run by hand from Actions.
- `kalman-v4data.yml` and `kalman-v4.yml` need an Environment named `TaehoonServer` with the secret `FRED_API_KEY` (Settings → Environments).

## Crypto grid research (separate, offline only)

- [Crypto research handoff](research/kalman_crypto/README.md)
- [Key results and limitations](research/kalman_crypto/docs/HANDOFF.md)
- [Task registry](research/kalman_crypto/docs/TASK_REGISTRY.md)

## KALMAN AI web app (research & paper only)

- [app/README.md](app/README.md) — 10-screen responsive web app (Dashboard, Market Radar, AI Signal, Grid/Capital/Risk Manager, Research Lab, Performance, Alerts, System). Reads `research/kalman_crypto` evidence via a committed snapshot or Google Drive, and Upbit public quotes. No order or key handling.
