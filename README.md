# How Wrong Is the Crowd?

**Testing Bitcoin prediction markets against model-free option bounds**

![Python](https://img.shields.io/badge/python-3.12-1F3A5F) ![License: MIT](https://img.shields.io/badge/license-MIT-1F3A5F) ![Status](https://img.shields.io/badge/status-in%20progress-D1603D)

Prediction markets let people bet on questions like *"Will Bitcoin reach $80,000 in March?"* Recent studies compare those prices with options and report mispricing. But they judge the bets with Black-Scholes-style formulas.

**So is the crowd wrong, or is the formula wrong?** This project measures how much of the gap survives when no pricing model is assumed.

![Polymarket prices compared with model-free limits](docs/pilot.png)

*Feasibility pilot: one snapshot, 16 March 2026, 14:00 UTC. Grey bars are the prices allowed by no-arbitrage alone.*

## What the pilot suggests

Across five snapshots of that day (65 overlapping observations, 17 bets):

| | |
|---|---|
| More than 2 points from the simple touch formula | 49 of 65 |
| Outside the model-free limits | **0 of 65** |
| Median width of the limits | 30 points |

This is one day of data and the limits are wide, so it shows that the test is feasible. It is not a conclusion.

## Method

A "reach" bet pays $1 if Bitcoin touches a level $B$ at any time. For $B$ above today's price, [Brown, Hobson and Rogers (2001)](https://doi.org/10.1111/1467-9965.00116) show that option prices alone bound what it can be worth:

```math
\text{Upper limit} = \min_{K \lt B} \frac{C(K)}{B-K}
```

```math
\text{Lower limit} = P(S_T \ge B) + \max\left(0, \max_{y \lt B} \frac{C(B)-P(y)}{B-y}\right)
```

where $C(K)$ and $P(y)$ are call and put prices, and $P(S_T \ge B)$ is the risk-neutral probability of ending above $B$. A price outside these limits is mispriced (before costs) in any model where prices move continuously. A price inside may only reflect a disagreement about models.

```mermaid
flowchart LR
    A[Polymarket trades] --> C[Parse contracts]
    B[Deribit option trades] --> D[Volatility surface]
    C --> E[Bounds and models]
    D --> E
    E --> F[Statistics]
    E --> G[Dashboard]
```

## Progress

- [x] **1. Data:** 2.2 million prediction-market trade records and 419,000 option trades, March 2026
- [x] **2. Contracts:** 3,868 bets parsed; all 3,802 that could be tested match their recorded winner
- [x] **3. Pricing:** digitals, touch prices and bounds, with the hedges tested on random price paths
- [x] **4. Volatility surface:** SVI curves for all 748 hours; median out-of-sample error 0.68 volatility points, against 3.03 for a flat volatility
- [ ] **5. Decomposition:** real mispricing versus model error
- [ ] **6. Realistic models:** Heston, Bates and local volatility
- [ ] **7. Statistics:** block bootstrap and a holdout month
- [ ] **8. Dashboard and paper**

## Run it

```bash
pip install -r requirements.txt
pytest                                    # tests
python src/download_data.py polymarket    # about 4.4 GB, one file at a time
python src/download_data.py deribit
python src/check_data.py                  # data quality report
python src/contracts.py                   # turn bet names into contracts
python src/validate_contracts.py          # check them against real prices
python src/surface.py                     # fit the volatility surface (about 8 minutes)
python src/check_surface.py               # check it on unseen trades
```

Downloads can be stopped and restarted. Only the Bitcoin rows are kept.

## Layout

| Path | Contents |
|---|---|
| `src/` | Data download, quality checks and contract parsing, pricing |
| `tests/` | Automatic tests |
| `pilot/` | One-day feasibility pilot |
| `docs/` | Figures |

## Data and credits

- Polymarket trades: Qin and Yang (2026), [Polymarket-v1](https://huggingface.co/datasets/TimeSeventeen/Polymarket-v1), CC-BY 4.0.
- Option trades: Deribit public history API.
- Bitcoin prices: Binance public market data.
- Closest prior work: [Portnaya (2026)](https://arxiv.org/abs/2606.19517) and [Fabi, Marfè, Ruffo and Schönleber (2026)](https://fc26.ifca.ai/defi/papers/market-efficiency-prediction-markets.pdf).

Research only. Nothing here is trading advice, and no bets were placed.
