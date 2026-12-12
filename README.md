# How Wrong Is the Crowd?

**Testing Bitcoin prediction markets against model-free option bounds**

![Python](https://img.shields.io/badge/python-3.12-1F3A5F) ![License: MIT](https://img.shields.io/badge/license-MIT-1F3A5F) ![Status](https://img.shields.io/badge/status-in%20progress-D1603D)

Prediction markets let people bet on questions like *"Will Bitcoin reach $80,000 in March?"* Recent studies compare those prices with options and report mispricing. But they judge the bets with Black-Scholes-style formulas.

**So is the crowd wrong, or is the formula wrong?** This project measures how much of the gap survives when no pricing model is assumed.

![How much of the reported mispricing is provably real](docs/headline.png)

## First result: March 2026

27,055 bet-hours across 553 Bitcoin "reach" and "dip" bets. Each hour uses only data available at that hour.

| | |
|---|---|
| Average gap from the simple formula (what earlier studies call mispricing) | **2.8 points** |
| Share of bet-hours outside the model-free limits | 9.6% |
| ... by more than trading costs, option costs and the cost of locked-up cash | **0.1%** |
| Average gap that is certainly real | **0.002 points** |

**So far, almost all of the reported mispricing could be model error.** Most prices outside the limits are long shots stuck at the platform's minimum price of 0.1 cents.

Caveats: for bets lasting a day, no option expires inside the window, so only the upper limit applies. Costs are estimated. Statistical tests come in step 7. A one-day pilot ([image](docs/pilot.png)) found the same pattern.

## Second result: realistic models

Every bet-hour was also priced with three models that each fit the same option prices: **Heston** (random volatility), **Bates** (Heston plus jumps) and **local volatility** (fits the surface exactly). The touch prices come from Monte Carlo with exact handling of the path maximum between time steps. The range of the three answers is a "reasonable model" band.

| Share of 27,055 bet-hours | |
|---|---|
| Different from the simple formula, after costs | 44.6% |
| Different from Black-Scholes with the right volatility, after costs | 41.1% |
| Outside the realistic-model band, after costs | **11.6%** |
| Outside the model-free limits, after costs | **0.1%** |

The band is 0.9 points wide on average, against 15.1 points for the model-free limits. The models' own prices sit inside those limits 99.6% of the time. Of the bet-hours outside the band, 81% are priced *above* every model, mostly long shots.

**So the answer depends on what you are willing to assume.** With no assumptions, almost nothing is provably mispriced. If you trust that Bitcoin moves like one of these standard models, about one bet-hour in nine is mispriced, nearly always too high.

Fit to option prices (median / 90th percentile, volatility points): Bates 1.10 / 1.67, local volatility 1.14 / 1.51, Heston 1.68 / 2.07. Heston's smile shape is too rigid to reach 1 point on Bitcoin options, which is why the band uses all three.

## Method

A "reach" bet pays $1 if Bitcoin touches a level $B$ at any time. For $B$ above today's price, [Brown, Hobson and Rogers (2001)](https://doi.org/10.1111/1467-9965.00116) show that option prices alone bound what it can be worth:

```math
\text{Upper limit} = \min_{K \lt B} \frac{C(K)}{B-K}
```

```math
\text{Lower limit} = P(S_T \ge B) + \max\left(0, \max_{y \lt B} \frac{C(B)-P(y)}{B-y}\right)
```

where $C(K)$ and $P(y)$ are call and put prices, and $P(S_T \ge B)$ is the risk-neutral probability of ending above $B$. A price outside these limits is mispriced (before costs) in any model where prices move continuously. A price inside may only reflect a disagreement about models.

Two details matter in practice. Options expiring after the bet give the upper limit and those expiring before give the lower one. And because the Bitcoin forward sits above spot by the funding cost, the barrier is moved to $B \cdot F/S$ on whichever side keeps each limit valid.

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
- [x] **5. Compare:** every bet-hour compared with its limits; the gap split into "certainly real" and "could be model error"
- [x] **6. Realistic models:** Heston, Bates and local volatility priced every bet-hour; 11.6% sit outside their band after costs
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
python src/compare.py                     # compare bets with their limits; writes results/ and the chart
python src/realistic.py                   # price every bet-hour with three models (about 4 hours; resumable)
python src/report_models.py               # the three percentages; writes results/models.csv
```

Downloads can be stopped and restarted. Only the Bitcoin rows are kept.

## Layout

| Path | Contents |
|---|---|
| `src/` | Data download, quality checks, contract parsing, pricing, volatility surface, models |
| `tests/` | Automatic tests |
| `pilot/` | One-day feasibility pilot |
| `docs/` | Figures |

## Data and credits

- Polymarket trades: Qin and Yang (2026), [Polymarket-v1](https://huggingface.co/datasets/TimeSeventeen/Polymarket-v1), CC-BY 4.0.
- Option trades: Deribit public history API.
- Bitcoin prices: Binance public market data.
- Closest prior work: [Portnaya (2026)](https://arxiv.org/abs/2606.19517) and [Fabi, Marfè, Ruffo and Schönleber (2026)](https://fc26.ifca.ai/defi/papers/market-efficiency-prediction-markets.pdf).

Research only. Nothing here is trading advice, and no bets were placed.
