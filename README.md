# How Wrong Is the Crowd?

**Testing Bitcoin prediction markets against model-free option bounds**

![Python](https://img.shields.io/badge/python-3.12-1F3A5F) ![License: MIT](https://img.shields.io/badge/license-MIT-1F3A5F) ![Status](https://img.shields.io/badge/status-complete-1F3A5F)

Prediction markets let people bet on questions like *"Will Bitcoin reach $80,000 in March?"* Recent studies compare those prices with options and report mispricing. But they judge the bets with Black-Scholes-style formulas.

**So is the crowd wrong, or is the formula wrong?** This project measures how much of the gap survives when no pricing model is assumed.

**Answer:** almost none of it. Read the [5-page paper](paper/paper.pdf), or open the **[live dashboard](https://how-wrong-is-the-crowd.vercel.app)** to see any bet hour by hour.

**Data:** eight months (September 2025 to April 2026), 1,463 Bitcoin "reach" and "dip" bets, 127,645 bet-hours. The method was designed on March 2026 only, then run on the other seven months with no setting changed.

![How much of the reported mispricing is provably real](docs/headline.png)

*The chart shows March 2026, the design month.*

## Main result

A bet-hour is one bet in one hour with at least three orders. Each uses only data available at that hour, and every share is after trading costs. Brackets are 95% intervals.

| | March 2026 (design) | Other seven months (holdout) |
|---|---|---|
| Average gap from the simple formula (what earlier studies call mispricing) | 2.84 pts (2.60 to 3.06) | 2.28 pts (2.06 to 2.49) |
| Average gap that is certainly real | **0.002 pts** (0.001 to 0.004) | **0.002 pts** (0.001 to 0.003) |
| Outside the model-free limits | **0.1%** (0.1% to 0.2%) | **0.2%** (0.1% to 0.3%) |
| Outside the realistic-model band | 11.6% (10.2% to 13.2%) | 16.3% (13.9% to 18.7%) |
| ... of which priced too high | 81% (75% to 89%) | 70% (59% to 79%) |
| Different from Black-Scholes | 41.1% (35.1% to 50.1%) | 43.8% (40.2% to 47.7%) |

**The answer depends on what you are willing to assume.** With no pricing model, almost nothing is provably mispriced. If you trust that Bitcoin moves like one of three standard models (Heston, Bates or local volatility, each fitted to the same option prices every hour), about one bet-hour in six is mispriced.

## Month by month

| Month | Outside the limits | Outside the models | ... of which too high |
|---|---|---|---|
| September 2025 | 0.01% | 11.8% | 87% |
| October 2025 | 0.03% | 26.6% | 71% |
| November 2025 | 0.14% | 20.6% | 76% |
| December 2025 | 0.15% | 9.2% | 63% |
| January 2026 | 0.03% | 13.5% | 9% |
| February 2026 | 0.32% | 19.9% | 89% |
| March 2026 (design) | 0.11% | 11.6% | 81% |
| April 2026 | 0.31% | 13.7% | 84% |

- **What holds:** in every month, about 0.3% or less of bet-hours is provably mispriced.
- **What changes:** the direction. Bets were usually priced above the models, but in January 2026, 91% of the bet-hours outside the models were priced *below* them.
- **Two patterns:** long-dated "reach" bets (Bitcoin at $150,000 by the end of 2025) are the most overpriced. Week and month "dip" bets are more often too cheap.

I looked into October and January after seeing the results, so treat the two patterns as ideas, not tests.

## Does the crowd forecast well?

Yes, as well as the models. On 744 settled holdout bets, the market's Brier score is 0.059 and the five benchmarks score 0.058 to 0.060. No difference can be told apart from zero.

The prices are also well calibrated. Counting each settled bet once per price level, at its first price there:

| Average price | 15¢ | 27¢ | 42¢ | 57¢ | 71¢ |
|---|---|---|---|---|---|
| How often it happened | 15% | 27% | 40% | 58% | 73% |

## Is it tradable?

No. Each rule trades one hour after the signal, pays half the spread and holds to settlement. Over all eight months, no rule earns a profit that can be told apart from zero:

| Trade when the price is... | Trades | Profit per $1 bet | 95% interval |
|---|---|---|---|
| outside the realistic-model band | 840 | +1.0¢ | −2.2¢ to +4.7¢ |
| outside the model-free limits | 79 | +0.7¢ | −4.5¢ to +5.0¢ |
| far from the simple formula | 1,042 | +0.4¢ | −2.5¢ to +3.0¢ |

Single months mislead. Trading outside the limits won all 9 of its trades in February, then faded to +0.6¢ over the seven holdout months. Trading against the models made +21.6¢ per $1 in November, when Bitcoin fell sharply, and lost money in December and January.

## How the intervals are built

All the bets ride on the same Bitcoin path, so bet-hours on the same days are not independent. Every interval comes from a **moving-block bootstrap**: resample runs of 7 consecutive days, keep every bet-hour on those days, recompute, and repeat 2,000 times.

## Limits of this study

- One asset, over eight months in which its price mostly fell.
- The first holdout month was February. The other six were added after I had seen February's result, though nothing was tuned.
- April data ends on 28 April, and day bets exist only in March and April.
- The lower limit assumes Bitcoin does not jump across the bet's level. Trading costs are estimates.
- No option expires inside a one-day window, so day bets have only an upper limit.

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

- [x] **1. Data:** 9.3 million prediction-market records and 3.3 million option trades over eight months
- [x] **2. Contracts:** 14,330 of 14,389 bets parsed; 13,759 of the 13,764 that could be tested match their recorded winner, and the other five are borderline cases
- [x] **3. Pricing:** digitals, touch prices and bounds, with the hedges tested on random price paths
- [x] **4. Volatility surface:** an SVI curve per expiry every hour; median error on the next hour's trades 0.64 volatility points, against 2.47 for a flat volatility
- [x] **5. Compare:** every bet-hour compared with its limits; the gap split into "certainly real" and "could be model error"
- [x] **6. Realistic models:** Heston, Bates and local volatility priced every bet-hour; 15.3% sit outside their band after costs
- [x] **7. Statistics:** block-bootstrap intervals on every headline number, forecast scores, regression and a trading test, on March and then on seven holdout months
- [x] **8. Dashboard and paper:** a [live dashboard](https://how-wrong-is-the-crowd.vercel.app) (plus a Streamlit version to run locally) to look at any bet, and a [5-page paper](paper/paper.pdf)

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
python src/realistic.py                   # price every bet-hour with three models (2 to 4 hours a month; resumable)
python src/report_models.py               # the three percentages; writes results/models.csv
python src/stats.py                       # confidence intervals, forecasts, regression, trading; writes results/statistics.csv

# Holdout: the same steps for each other month (PowerShell: $env:MONTH = "2026-02")
MONTH=2026-02 python src/download_data.py deribit   # and polymarket, then every step above
python src/stats.py pool                  # every statistic on all months together, and on the holdout months alone

# Dashboard and paper
python src/export_app_data.py             # small files for the dashboard (app_data/)
streamlit run streamlit_app.py            # the dashboard, at http://localhost:8501
python src/export_web.py                  # JSON for the live web dashboard (web/, deployed by Vercel on every push)
python paper/figures.py                   # paper figures; then build paper/paper.tex with pdflatex
```

Downloads can be stopped and restarted. Only the Bitcoin rows are kept.

## Layout

| Path | Contents |
|---|---|
| `src/` | Data download, quality checks, contract parsing, pricing, volatility surface, models |
| `tests/` | Automatic tests |
| `pilot/` | One-day feasibility pilot |
| `docs/` | Figures |
| `streamlit_app.py`, `app_data/` | Dashboard and the small files it reads |
| `web/` | Static version of the dashboard, live at https://how-wrong-is-the-crowd.vercel.app |
| `paper/` | The paper, its LaTeX source and figure script |

## Data and credits

- Polymarket trades: Qin and Yang (2026), [Polymarket-v1](https://huggingface.co/datasets/TimeSeventeen/Polymarket-v1), CC-BY 4.0.
- Option trades: Deribit public history API.
- Bitcoin prices: Binance public market data.
- Closest prior work: [Portnaya (2026)](https://arxiv.org/abs/2606.19517) and [Fabi, Marfè, Ruffo and Schönleber (2026)](https://fc26.ifca.ai/defi/papers/market-efficiency-prediction-markets.pdf).

Research only. Nothing here is trading advice, and no bets were placed.
