# KALMAN-EXEC results: cost of getting the leverage (research only, no orders)

Run 48674104621, data to 2026-12-10, yfinance total-return closes, free data.
Gap = leveraged ETF daily return minus the ideal `k × underlying − (k−1) × T-bill`, annualized.
Divide by (k−1) for the cost per borrowed dollar above T-bill. The kalman_target simulation assumed T-bill + 0.5%.

| ETF | k | Gap full | Gap last 5y | Gap last 2y | Cost per borrowed $ (last 2y) | Tracking error (last 2y) |
|---|---|---|---|---|---|---|
| SSO (SPY) | 2 | −1.5% | −1.8% | −2.2% | T-bill +2.2% | 2.2% |
| UPRO (SPY) | 3 | −2.2% | −3.0% | −3.5% | T-bill +1.7% | 3.5% |
| QLD (QQQ) | 2 | −1.7% | −1.8% | −2.0% | T-bill +2.0% | 1.2% |
| TQQQ (QQQ) | 3 | −2.2% | −3.3% | −3.7% | T-bill +1.8% | 2.2% |
| UBT (TLT) | 2 | −0.6% | −0.9% | −0.5% | T-bill +0.5% | 4.7% |
| TMF (TLT) | 3 | −2.3% | −2.9% | −3.2% | T-bill +1.6% | 2.1% |
| UST (IEF) | 2 | −0.7% | −0.5% | −0.2% | T-bill +0.2% | 3.5% |
| UGL (GLD) | 2 | −2.5% | −2.4% | −2.9% | T-bill +2.9% | 3.5% |

Tracking error on the bond ETFs is partly close-time mismatch, not real cost.

## Comparison of routes (per borrowed dollar, above T-bill)

| Route | Cost | Measured? | Practical notes |
|---|---|---|---|
| Simulation assumption | +0.5% | — | kalman_target |
| Broker margin, IBKR Pro (Dec 2026 page) | +1.5% (<$100k), +1.0% ($100k–1M), +0.75% (>$1M); benchmark 3.89% | published rate | Simple, any weights; margin calls in drawdowns; Korean brokers' US-stock margin is limited, check your broker |
| Futures (ES/MES, NQ/MNQ, ZN, ZB/UB, GC/MGC) | usually close to the risk-free rate plus a small basis | not measured (no free clean roll data) | Cheapest at size; Treasury contracts are ~$100k+ notional so small books can't match weights; roll every quarter |
| Leveraged ETFs | +0.2% (UST) to +2.9% (UGL), equity ~+2% | measured above | No margin call, but only 2×/3× steps and gold leg is expensive |

## What this means for the 20% target

- Average leverage 2.3× means ~1.3 borrowed dollars per dollar of capital.
- Each extra 1% of borrowing cost above the simulation's +0.5% costs ~1.3% of CAGR.
- Dev CAGR 20.3% therefore becomes roughly 19.0% with IBKR margin under $100k, and ~18–18.5% via equity leveraged ETFs.
- Futures would roughly keep the simulated number at large size but are hard to apply to a small account.
