# How Wrong Is the Crowd?

**Testing Bitcoin and Ethereum prediction markets against model-free option bounds**

![Python](https://img.shields.io/badge/python-3.12-1F3A5F) ![License: MIT](https://img.shields.io/badge/license-MIT-1F3A5F) ![Status](https://img.shields.io/badge/status-complete-1F3A5F)

Prediction markets let people bet on questions like *"Will Bitcoin reach $80,000 in March?"* Recent studies compare those prices with options and report mispricing. But they judge the bets with Black-Scholes-style formulas.

**So is the crowd wrong, or is the formula wrong?** This project measures how much of the gap survives when no pricing model is assumed.

**Answer:** almost none of it. Read the [6-page paper](paper/paper.pdf), or open the **[live dashboard](https://how-wrong-is-the-crowd.vercel.app)** to see any bet hour by hour, for either coin.

**Data:** eight months (September 2025 to April 2026), 1,511 Bitcoin "reach" and "dip" bets (129,102 bet-hours) and 1,226 Ethereum bets (60,673 bet-hours). The method was designed on Bitcoin in March 2026 only, then run on the other seven Bitcoin months and all eight Ethereum months with no setting changed.

![How much of the reported mispricing is provably real](docs/headline.png)

*The chart shows Bitcoin in March 2026, the design month.*

## Main result

A bet-hour is one bet in one hour with at least three orders. Each uses only data available at that hour, and every share is after trading costs. Brackets are 95% intervals.

| | Bitcoin, March 2026 (design) | Bitcoin, other seven months | Ethereum, all eight months |
|---|---|---|---|
| Average gap from the simple formula (what earlier studies call mispricing) | 2.84 pts (2.60 to 3.06) | 2.28 pts (2.07 to 2.49) | 1.95 pts (1.79 to 2.12) |
| Average gap that is certainly real | **0.002 pts** (0.001 to 0.004) | **0.002 pts** (0.001 to 0.003) | **0.017 pts** (0.007 to 0.033) |
| Outside the model-free limits | **0.1%** (0.1% to 0.2%) | **0.2%** (0.1% to 0.3%) | **0.3%** (0.2% to 0.5%) |
| Outside the realistic-model band | 11.6% (10.2% to 13.2%) | 16.4% (14.0% to 18.7%) | 13.3% (11.2% to 15.5%) |
| ... of which priced too high | 81% (75% to 89%) | 70% (58% to 78%) | 52% (41% to 64%) |
| Different from Black-Scholes | 41.1% (35.1% to 50.1%) | 44.0% (40.5% to 47.8%) | 40.5% (36.7% to 44.4%) |

**The answer depends on what you are willing to assume.** With no pricing model, almost nothing is provably mispriced. If you trust that the coin moves like one of three standard models (Heston, Bates or local volatility, each fitted to the same option prices every hour), about one bet-hour in six is mispriced on Bitcoin and one in seven on Ethereum.

**The costs matter, so they were also measured.** The main table charges half the Polymarket spread, 1 cent to trade the hedge, and 4% a year on cash locked until settlement. With no costs at all, 19.3% of Bitcoin holdout bet-hours sit outside the limits. Replacing the assumed 1 cent with a hedge cost measured from 4.1 million Deribit option trades (each trade's price against Deribit's mark price, the exchange fee, and the futures fee if the level is touched) gives:

| Share outside the limits | Bitcoin, holdout months | Ethereum |
|---|---|---|
| No costs | 19.3% | 10.1% |
| Spread only | 15.6% | 5.4% |
| Assumed costs (main table) | 0.17% | 0.32% |
| **Measured hedge cost** | **1.25%** (0.67% to 2.05%) | **0.37%** (0.21% to 0.56%) |
| Measured hedge cost, no charge for locked cash | 6.1% | 0.48% |

The hedge itself is cheap, about 0.3 cents per $1 at the median. The charge for locked cash does the most work, because many bets run for months. Under every combination tested that charges for both, at most 1.3% of Bitcoin bet-hours are outside the limits, against 16.4% outside the models. Scripts: `src/sensitivity.py` and `src/hedge_cost.py`.

**Price jumps don't change the Bitcoin result.** The usual lower limit assumes the price can't jump over the bet's level. A second, weaker lower limit drops that assumption (see Method). Every Bitcoin violation is above the upper limit, which never needed it. On Ethereum about half the violations are below the lower limit, mostly in long-dated dip bets, and 0.09% of bet-hours stay below the jump-proof one, all of them in October and November 2025.

## Month by month

| Month | Bitcoin: outside the limits | outside the models | too high | Ethereum: outside the limits | outside the models | too high |
|---|---|---|---|---|---|---|
| September 2025 | 0.10% | 12.1% | 85% | 0.14% | 14.4% | 45% |
| October 2025 | 0.03% | 26.6% | 71% | 0.78% | 20.3% | 47% |
| November 2025 | 0.14% | 20.6% | 76% | 0.51% | 10.2% | 27% |
| December 2025 | 0.15% | 9.1% | 62% | 0.32% | 11.2% | 48% |
| January 2026 | 0.03% | 13.7% | 10% | 0.09% | 9.8% | 23% |
| February 2026 | 0.32% | 19.9% | 89% | 0.40% | 18.9% | 93% |
| March 2026 | 0.11% (design) | 11.6% | 81% | 0.21% | 10.9% | 47% |
| April 2026 | 0.31% | 13.7% | 84% | 0.12% | 9.9% | 49% |

- **What holds:** in every month, under 1% of bet-hours is provably mispriced, on either coin.
- **What changes:** the direction. Bitcoin bets were usually priced above the models, but in January 2026, 90% of the bet-hours outside the models were priced *below* them. Ethereum leans slightly low in most months, and February 2026 leaned strongly high on both coins.
- **Two patterns:** long-dated "reach" bets (Bitcoin at $150,000 by the end of 2025) are the most overpriced on both coins. Week and month "dip" bets are more often too cheap.

I looked into October and January after seeing the results, so treat the two patterns as ideas, not tests.

## Does the crowd forecast well?

Yes, as well as the models. On 783 settled Bitcoin holdout bets, the market's Brier score is 0.065 and the five benchmarks score 0.064 to 0.066. On 839 settled Ethereum bets, the market scores 0.068 and the models 0.067 to 0.068. No difference can be told apart from zero.

The Bitcoin prices are also well calibrated. Counting each settled bet once per price level, at its first price there:

| Average price | 15¢ | 27¢ | 42¢ | 57¢ | 71¢ |
|---|---|---|---|---|---|
| How often it happened | 15% | 27% | 41% | 58% | 73% |

Ethereum prices in the middle run slightly high: bets at 27¢, 42¢ and 56¢ happened 23%, 37% and 53% of the time.

## Is it tradable?

Each rule trades one hour after the signal, pays half the spread and holds to settlement.

| Trade when the price is... | Bitcoin, all months | Ethereum, all months |
|---|---|---|
| outside the realistic-model band | +1.5¢ (−1.8¢ to +5.1¢), 876 trades | **+4.7¢ (+1.6¢ to +8.4¢)**, 625 trades |
| outside the model-free limits | +0.8¢ (−3.8¢ to +4.8¢), 86 trades | −2.4¢ (−13.7¢ to +7.5¢), 71 trades |
| far from the simple formula | +0.3¢ (−2.6¢ to +2.8¢), 1,084 trades | +0.4¢ (−2.2¢ to +3.0¢), 775 trades |

**Bitcoin: no.** No rule earns a profit that can be told apart from zero. Single months mislead: trading outside the limits won all 9 of its trades in February, then faded to +0.8¢ over the seven holdout months. Trading against the models made +21.6¢ per $1 in November, when Bitcoin fell sharply, and lost 8.0¢ in December.

**Ethereum: maybe.** Trading against the model band made +4.7¢ per $1, and it was positive in all eight months. Six rules were tested, so the p-value is corrected for that, resampling all six on the same days to keep their dependence. The raw p-value of 0.004 becomes 0.025 with the Holm correction and 0.048 with the Romano–Wolf step-down (`src/multiple_testing.py`). It survives, but only just. The test also ignores order-book depth, and Ethereum bets trade less (a median of 6 orders an hour, against 8 for Bitcoin). It's a lead to check on later months, not a finding.

## How the intervals are built

All the bets on one coin ride on the same price path, so bet-hours on the same days are not independent. Every interval comes from a **moving-block bootstrap**: resample runs of 7 consecutive days, keep every bet-hour on those days, recompute, and repeat 2,000 times.

## Limits of this study

- Two coins, over eight months in which both mostly fell.
- The first Bitcoin holdout month was February. The other six were added after I had seen February's result, though nothing was tuned. No Ethereum month was looked at before the method was fixed.
- April data ends on 28 April, and Bitcoin day bets exist only in March and April.
- Trading costs are estimates. The measured hedge cost uses trade prices against Deribit's mark price, so it ignores order-book depth, on Deribit and on Polymarket. The jump-proof lower limit is weaker than the usual one and needs an option expiry inside the bet's window.
- No option expires inside a one-day window, so day bets have only an upper limit.

## Method

A "reach" bet pays $1 if the coin touches a level $B$ at any time. For $B$ above today's price, [Brown, Hobson and Rogers (2001)](https://doi.org/10.1111/1467-9965.00116) show that option prices alone bound what it can be worth:

```math
\text{Upper limit} = \min_{K \lt B} \frac{C(K)}{B-K}
```

```math
\text{Lower limit} = P(S_T \ge B) + \max\left(0, \max_{y \lt B} \frac{C(B)-P(y)}{B-y}\right)
```

where $C(K)$ and $P(y)$ are call and put prices, and $P(S_T \ge B)$ is the risk-neutral probability of ending above $B$. A price outside these limits is mispriced (before costs) in any model where prices move continuously. A price inside may only reflect a disagreement about models.

The upper limit holds even if the price jumps. The lower one doesn't, so the project also uses a **jump-proof lower limit**: if the coin closes above $B$ on any option expiry before the bet ends, it must have touched $B$ on the way, however it got there. So the bet is worth at least the dearest of those digitals:

```math
\text{Jump-proof lower limit} = \max_{t \le T} P(S_t \ge B)
```

Two details matter in practice. Options expiring after the bet give the upper limit and those expiring before give the lower one. And because the forward sits above spot by the funding cost, the barrier is moved to $B \cdot F/S$ on whichever side keeps each limit valid.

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

- [x] **1. Data:** Polymarket records for both coins, 3.3 million Bitcoin and 1.6 million Ethereum option trades over eight months
- [x] **2. Contracts:** all but one of 14,389 Bitcoin bets parsed; 13,817 of the 13,822 that could be tested match their recorded winner, and the other five are borderline cases. All 13,806 Ethereum bets parsed, and every reach and dip bet that could be tested matches.
- [x] **3. Pricing:** digitals, touch prices and bounds, with the hedges tested on random price paths
- [x] **4. Volatility surface:** an SVI curve per expiry every hour; on Bitcoin, median error on the next hour's trades 0.64 volatility points, against 2.38 for a flat volatility
- [x] **5. Compare:** every bet-hour compared with its limits; the gap split into "certainly real" and "could be model error"
- [x] **6. Realistic models:** Heston, Bates and local volatility priced every bet-hour; 15.4% of Bitcoin and 13.3% of Ethereum bet-hours sit outside their band after costs
- [x] **7. Statistics:** block-bootstrap intervals on every headline number, forecast scores, regression and a trading test, on March, on seven Bitcoin holdout months and on eight Ethereum months
- [x] **8. Dashboard and paper:** a [live dashboard](https://how-wrong-is-the-crowd.vercel.app) with a coin switch (plus a Streamlit version to run locally) to look at any bet, and a [6-page paper](paper/paper.pdf)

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
python src/realistic.py                   # price every bet-hour with three models (2 to 9 hours a month; resumable)
python src/jump_bound.py                  # add the jump-proof lower limit
python src/report_models.py               # the three percentages; writes results/models.csv
python src/stats.py                       # confidence intervals, forecasts, regression, trading; writes results/statistics.csv

# Holdout: the same steps for each other month (PowerShell: $env:MONTH = "2026-02")
MONTH=2026-02 python src/download_data.py deribit   # and polymarket, then every step above
python src/stats.py pool                  # every statistic on all months together, and on the holdout months alone

# Ethereum: the same steps with ASSET=eth (PowerShell: $env:ASSET = "eth")
ASSET=eth MONTH=2026-02 python src/contracts.py
ASSET=eth python src/stats.py pool

# Dashboard and paper (run the two exports once per coin)
python src/export_app_data.py             # small files for the dashboard (app_data/)
streamlit run streamlit_app.py            # the dashboard, at http://localhost:8501
python src/export_web.py                  # JSON for the live web dashboard (web/, deployed by Vercel on every push)
python paper/figures.py                   # paper figures; then build paper/paper.tex with pdflatex
```

Downloads can be stopped and restarted. Each Polymarket day keeps the rows for both coins, so it is downloaded once. Days after April 2026 come from a newer copy of the dataset that asks for a free Hugging Face login first (`hf auth login`).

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
- Coin prices: Binance public market data.
- Closest prior work: [Portnaya (2026)](https://arxiv.org/abs/2606.19517) and [Fabi, Marfè, Ruffo and Schönleber (2026)](https://fc26.ifca.ai/defi/papers/market-efficiency-prediction-markets.pdf).

Research only. Nothing here is trading advice, and no bets were placed.
