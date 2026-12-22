"""Step 7: put a confidence interval on every headline number.

    python src/stats.py [data/realistic.parquet]

Every bet rides on the same Bitcoin path, so bet-hours on the same days are not
independent. Every interval here comes from a moving-block bootstrap over
calendar days: draw runs of 7 consecutive days (wrapping round the month) until
the month is full, keep every row from those days, recompute, repeat.

Each statistic is a ratio of sums, so the bootstrap only needs one row of sums
per day; that makes 2,000 repeats take seconds.

Four questions:
  1. Headline shares and gaps from steps 5 and 6.
  2. Who forecasts better? Brier scores of the market and the models, one price per bet.
  3. When are gaps largest? A regression of the gap on time left, distance, weekend and activity.
  4. Is it tradable? Trade one hour late, pay the spread, hold to settlement.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from report_models import MODELS, judge
from period import DESIGN, SUFFIX, data, result

ROOT = Path(__file__).resolve().parents[1]
BLOCK_DAYS = 7
REPEATS = 2000
HORIZON = {"day": pd.Timedelta("6h"), "week": pd.Timedelta("5D"), "month": pd.Timedelta("5D"),
           "deadline": pd.Timedelta("5D")}
STALE = 1.5             # a forecast price must be at most 1.5 x the horizon before the end
ENTRY_DELAY = pd.Timedelta("1h")
FEE = 0.0               # Polymarket charged no trading fee on these markets; the spread is paid separately


# --- Bootstrap --------------------------------------------------------------

def block_days(n, rng, block=BLOCK_DAYS):
    """Indices of n days drawn as circular runs of `block` consecutive days."""
    starts = rng.integers(0, n, size=-(-n // block))
    return ((starts[:, None] + np.arange(block)) % n).ravel()[:n]


def bootstrap(daily, stat, repeats=REPEATS, seed=0, block=BLOCK_DAYS):
    """daily: one row of sums per day. stat: function of the column sums -> dict of numbers.
    Returns a table with the estimate and a 95% percentile interval for each number."""
    rng = np.random.default_rng(seed)
    values = daily.to_numpy(float)
    point = stat(pd.Series(values.sum(axis=0), daily.columns))
    draws = [stat(pd.Series(values[block_days(len(values), rng, block)].sum(axis=0), daily.columns))
             for _ in range(repeats)]
    draws = pd.DataFrame(draws)
    return pd.DataFrame({"estimate": pd.Series(point), "low": draws.quantile(0.025), "high": draws.quantile(0.975)})


def daily_sums(d, day, columns):
    """Sum `columns` within each day; days with no rows count as zeros."""
    days = pd.date_range(day.min(), day.max(), freq="D")
    return d.assign(_day=day)[columns + ["_day"]].groupby("_day").sum().reindex(days, fill_value=0)


# --- 1. Headline numbers ----------------------------------------------------

def headline(d):
    x = pd.DataFrame({
        "n": 1.0,
        "reported": d.reported.abs() * 100,
        "real": d.real.abs() * 100,
        "outside_limits": d.outside_limits.astype(float),
        "outside_models": d.outside_models.astype(float),
        "off_black_scholes": d.off_black_scholes.astype(float),
        "too_high": (d.outside_models & (d.band_gap > 0)).astype(float)})
    daily = daily_sums(x, d.H.dt.floor("D"), list(x.columns))

    def stat(s):
        return {"average gap from simple formula (pts)": s.reported / s.n,
                "average gap certainly real (pts)": s.real / s.n,
                "outside model-free limits": s.outside_limits / s.n,
                "outside realistic models": s.outside_models / s.n,
                "off Black-Scholes": s.off_black_scholes / s.n,
                "share of band violations that are too high": s.too_high / max(s.outside_models, 1)}
    return bootstrap(daily, stat)


# --- 2. Forecasts -----------------------------------------------------------

def forecasts(d):
    """One price per resolved bet: the last one at least HORIZON before the end, if not stale."""
    d = d[d.winner.isin(["Yes", "No"])]
    horizon = d.window.map(HORIZON)
    left = d.end - d.H
    d = d[(left >= horizon) & (left <= STALE * horizon)]
    f = d.sort_values("H").groupby("condition_id").tail(1).copy()
    f["outcome"] = (f.winner == "Yes").astype(float)
    f["band_mid"] = (f.band_low.clip(0, 1) + f.band_high.clip(0, 1)) / 2
    return f


FORECASTERS = {"market": "market", "Black-Scholes": "full", "simple formula": "simple",
               "Heston": "heston", "Bates": "bates", "local volatility": "localvol", "model band middle": "band_mid"}


def brier(f):
    x = pd.DataFrame({"n": 1.0}, index=f.index)
    for name, col in FORECASTERS.items():
        x[name] = (f[col].clip(0, 1) - f.outcome) ** 2
    x["yes"] = f.outcome
    daily = daily_sums(x, f.end.dt.floor("D"), list(x.columns))

    def stat(s):
        out = {f"Brier {k}": s[k] / s.n for k in FORECASTERS}
        out.update({f"market minus {k}": (s["market"] - s[k]) / s.n for k in FORECASTERS if k != "market"})
        out["share that happened"] = s.yes / s.n
        return out
    return bootstrap(daily, stat), len(f)


# --- 3. When are gaps largest? ----------------------------------------------

REGRESSORS = ["constant", "log days left", "distance (sd)", "weekend", "log orders"]


def design(d):
    distance = np.abs(np.log(d.level / d.spot)) / (d.atm_vol * np.sqrt(d.tau))
    return pd.DataFrame({"constant": 1.0, "log days left": np.log(d.tau * 365), "distance (sd)": distance,
                         "weekend": (d.H.dt.dayofweek >= 5).astype(float), "log orders": np.log(d.orders)},
                        index=d.index)


def regression(d):
    """Least squares of |market - band middle| (points) on the regressors, via per-day X'X and X'y."""
    d = d.dropna(subset=["atm_vol"])
    X = design(d)
    y = 100 * (d.market - (d.band_low.clip(0, 1) + d.band_high.clip(0, 1)) / 2).abs()
    k = len(REGRESSORS)
    parts = {f"xx{i}_{j}": X.iloc[:, i] * X.iloc[:, j] for i in range(k) for j in range(i, k)}
    parts.update({f"xy{i}": X.iloc[:, i] * y for i in range(k)})
    daily = daily_sums(pd.DataFrame(parts), d.H.dt.floor("D"), list(parts))

    def stat(s):
        A = np.empty((k, k))
        for i in range(k):
            for j in range(i, k):
                A[i, j] = A[j, i] = s[f"xx{i}_{j}"]
        b = np.linalg.solve(A, np.array([s[f"xy{i}"] for i in range(k)]))
        return dict(zip(REGRESSORS, b))
    return bootstrap(daily, stat), len(d)


# --- 4. Trading -------------------------------------------------------------

def trades(d, signal):
    """First signal per resolved bet; enter at the bet's next hourly price at least ENTRY_DELAY later.
    signal: +1 buy "Yes" (market too low), -1 buy "No" (market too high), 0 nothing."""
    d = d[d.winner.isin(["Yes", "No"])].sort_values("H")
    first = d[signal.reindex(d.index) != 0].groupby("condition_id").head(1)
    rows = []
    for r in first.itertuples():
        later = d[(d.condition_id == r.condition_id) & (d.H >= r.H + ENTRY_DELAY)]
        if later.empty:
            continue
        e = later.iloc[0]
        side = signal[r.Index]
        spread = 0.0 if np.isnan(e.half_spread) else e.half_spread
        cash = (e.market if side > 0 else 1 - e.market) + spread + FEE
        payoff = float((e.winner == "Yes") == (side > 0))
        rows.append(dict(condition_id=r.condition_id, signal_time=r.H, H=e.H, end=e.end, side=side,
                         cash=cash, payoff=payoff, pnl=payoff - cash))
    return pd.DataFrame(rows)


def trading(t):
    x = pd.DataFrame({"n": 1.0, "pnl": 100 * t.pnl, "cash": 100 * t.cash, "win": t.payoff})
    daily = daily_sums(x, t.H.dt.floor("D"), list(x.columns))

    def stat(s):
        return {"profit per trade (cents per $1 bet)": s.pnl / s.n,
                "profit per dollar of cash locked": s.pnl / s.cash,
                "share of trades that paid out": s.win / s.n}
    return bootstrap(daily, stat), len(t)


def signals(d):
    band = np.where(d.outside_models, -np.sign(d.band_gap), 0)
    limits = np.where(d.outside_limits, -np.sign(d.real), 0)
    simple = np.where(d.off_simple, -np.sign(d.market - d.simple), 0)
    return {"outside realistic models": pd.Series(band, d.index),
            "outside model-free limits": pd.Series(limits, d.index),
            "off simple formula": pd.Series(simple, d.index)}


# --- Report -----------------------------------------------------------------

def show(title, t, n=None, pct=()):
    print(f"\n{title}" + (f"  ({n} observations)" if n is not None else ""))
    out = t.astype(object)
    for row in out.index:
        f = "{:.1%}" if row in pct else "{:.3f}"
        out.loc[row] = [f.format(v) for v in t.loc[row]]
    print(out.to_string())


def run(path):
    return run_frame(judge(pd.read_parquet(path)))


def run_frame(d):
    results = {}
    h = headline(d)
    show("1. Headline numbers, with 95% intervals", h, len(d),
         pct=[i for i in h.index if "pts" not in i])
    results["headline"] = h
    b, n = brier(forecasts(d))
    show("2. Forecast accuracy (Brier score, lower is better)", b, n)
    results["brier"] = b
    r, n = regression(d)
    show("3. What makes the gap to the models bigger? (points per unit)", r, n)
    results["regression"] = r
    for name, s in signals(d).items():
        t = trades(d, s)
        if len(t) == 0:
            print(f"\n4. Trading '{name}': no trades")
            continue
        res, n = trading(t)
        show(f"4. Trading '{name}', one hour late, paying the spread", res, n,
             pct=["share of trades that paid out", "profit per dollar of cash locked"])
        results[f"trading: {name}"] = res
    return results


MONTHS = ["2025-09", "2025-10", "2025-11", "2025-12", "2026-01", "2026-02", "2026-03", "2026-04"]


def month_path(m, suffix=SUFFIX):
    return ROOT / "data" / (f"realistic{suffix}.parquet" if m == DESIGN else f"realistic_{m}{suffix}.parquet")


def months_ready(suffix=SUFFIX):
    return [m for m in MONTHS if month_path(m, suffix).exists()]


def pooled_frame(months, suffix=SUFFIX):
    """Judged bet-hours of several months together, each counted once."""
    d = pd.concat([judge(pd.read_parquet(month_path(m, suffix))).assign(month=m) for m in months], ignore_index=True)
    # the first hours of a month can appear in both files
    return d.drop_duplicates(["condition_id", "H"]).reset_index(drop=True)


def pooled(months, name):
    """Every statistic on several consecutive months at once; the day-block bootstrap runs across them."""
    d = pooled_frame(months)
    print(f"\n==== {name}: {', '.join(months)} ====")
    results = run_frame(d)
    out = pd.concat(results, names=["section", "number"])
    out.to_csv(ROOT / "results" / f"statistics_{name}{SUFFIX}.csv", float_format="%.5f")


if __name__ == "__main__":
    if sys.argv[1:] == ["pool"]:                 # python src/stats.py pool: all months, and the holdout months alone
        have = months_ready()
        pooled(have, "all")
        if SUFFIX == "":                         # for Ethereum every month is a holdout month
            pooled([m for m in have if m != DESIGN], "holdout")
        sys.exit()
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else data("realistic")
    results = run(path)
    if "trial" not in path.name:
        out = pd.concat(results, names=["section", "number"])
        (ROOT / "results").mkdir(exist_ok=True)
        out.to_csv(result("statistics"), float_format="%.5f")
