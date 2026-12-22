"""Replace the assumed 1-cent hedge cost with one measured from Deribit trades.

The upper limit is the price of a bundle of Deribit calls (puts for dip bets). Buying that bundle
costs its value times the relative cost of trading those options:
  - crossing the spread: how far each trade's price sat from Deribit's own mark price, on the side the
    taker paid (buyer above the mark, seller below), as a share of the mark;
  - the exchange fee: 0.03% of the underlying per option, capped at 12.5% of the option's price;
  - if the barrier is touched, the futures trade that completes the hedge: a 0.05% taker fee on
    B / |B - K| dollars of futures per dollar of payoff. It is charged in full, as if every bet touched.
Both are measured per bucket of moneyness and time to expiry, from every Deribit trade of the months
studied (block trades and combos excluded, since their prices are negotiated). For every bet-hour outside
the limits, the hedge is rebuilt from that hour's smile, so its exact strike and expiry pick the bucket.

    python src/hedge_cost.py            # Bitcoin
    ASSET=eth python src/hedge_cost.py  # Ethereum
"""
import re

import numpy as np
import pandas as pd

from compare import FUNDING_RATE, OPTION_COST, Smile
from pricing import touch_upper
from period import DESIGN, SUFFIX
from sensitivity import parts
from stats import ROOT, bootstrap, daily_sums, months_ready, pooled_frame

FEE_RATE, FEE_CAP = 0.0003, 0.125
FUTURES_FEE = 0.0005
OTM_EDGES = [-np.inf, 0, 0.05, 0.10, 0.20, 0.40, np.inf]     # below 0: in the money
DAY_EDGES = [0, 7, 30, 90, np.inf]
MONTHS = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}
NAME = re.compile(r"^[A-Z]+-(\d{1,2})([A-Z]{3})(\d{2})-(\d+)-([CP])$")


def option_trades():
    files = sorted((ROOT / "data" / ("deribit" + SUFFIX)).glob("*.parquet"))
    cols = ["timestamp", "price", "mark_price", "instrument_name", "index_price", "direction"]
    parts_ = []
    for f in files:
        d = pd.read_parquet(f)
        keep = d.block_trade_id.isna() if "block_trade_id" in d else pd.Series(True, index=d.index)
        if "combo_id" in d:
            keep &= d.combo_id.isna()
        parts_.append(d.loc[keep, cols])
    d = pd.concat(parts_, ignore_index=True)
    p = d.instrument_name.str.extract(NAME)
    d = d[p[0].notna()].copy()
    p = p.loc[d.index]
    expiry = pd.to_datetime(dict(year=2000 + p[2].astype(int), month=p[1].map(MONTHS),
                                 day=p[0].astype(int))) + pd.Timedelta("8h")
    t = pd.to_datetime(d.timestamp, unit="ms")
    strike = p[3].astype(float)
    call = p[4] == "C"
    d["days"] = (expiry - t).dt.total_seconds() / 86400
    d["otm"] = np.where(call, 1, -1) * np.log(strike / d.index_price)
    side = np.where(d.direction == "buy", 1, -1)
    d = d[(d.mark_price > 0) & (d.days > 0)]
    side = np.where(d.direction == "buy", 1, -1)
    d["spread"] = side * (d.price - d.mark_price) / d.mark_price
    d["fee"] = np.minimum(FEE_RATE / d.mark_price, FEE_CAP)
    return d


def bucket_table(d):
    d = d.assign(otm_b=pd.cut(d.otm, OTM_EDGES, right=False), day_b=pd.cut(d.days, DAY_EDGES, right=False))
    g = d.groupby(["otm_b", "day_b"], observed=True)
    t = pd.DataFrame({"trades": g.size(), "spread": g.spread.median().clip(lower=0), "fee": g.fee.median()})
    t["cost"] = t.spread + t.fee
    return t


def relative_cost(table, otm, days):
    key = pd.MultiIndex.from_arrays([pd.cut(np.asarray(otm, float), OTM_EDGES, right=False),
                                     pd.cut(np.asarray(days, float), DAY_EDGES, right=False)])
    rel = table.cost.reindex(key).to_numpy()
    return np.where(np.isnan(rel), table.cost.median(), rel)


def exact_hedges(bets):
    """For each bet-hour outside the limits, rebuild the hedge from that hour's smile: strike, expiry, value.

    Above the upper limit the hedge is the bundle of calls (puts for dip bets) behind that limit. Below
    the lower limit it is a digital plus a call/put spread at the barrier, so the barrier itself is used.
    """
    rows = []
    for month, g in bets.groupby("month"):
        tag = f"_{month}" if month != DESIGN else ""
        surface = pd.read_parquet(ROOT / "data" / f"surface{tag}{SUFFIX}.parquet")
        surface = surface[(surface.status == "ok") & surface.time.isin(g.H.unique())]
        smiles = {h: [Smile.from_row(r) for _, r in s.iterrows()] for h, s in surface.groupby("time")}
        for r in g.itertuples():
            sm = smiles.get(r.H)
            if not sm:
                rows.append((r.Index, np.nan, np.nan, np.nan, np.nan)); continue
            S = sm[0].spot
            B = r.level * S / r.spot
            reach = r.kind == "reach"
            if r.outside > 0:
                after = [s for s in sm if s.expiry >= r.end]
                if not after:
                    rows.append((r.Index, np.nan, np.nan, np.nan, np.nan)); continue
                up = min(after, key=lambda s: s.expiry)
                b = B if reach else B * up.forward / up.spot
                lim = touch_upper(S, b, up.strikes, up.C, up.P)
                K = lim.strike if lim.strike is not None else b
                otm = (1 if reach else -1) * np.log(K / S)        # calls for reach, puts for dip
                fwd = FUTURES_FEE * b / abs(b - K) if K != b else 0.0
                rows.append((r.Index, otm, (up.expiry - r.H).total_seconds() / 86400, lim.value, fwd))
            else:
                rows.append((r.Index, abs(np.log(B / S)), r.tau * 365.25, r.lower, 0.0))
    return pd.DataFrame(rows, columns=["i", "otm", "days", "value", "futures"]).set_index("i")


def hedge_cost(bets, table):
    """Hedge cost in probability points for the bet-hours outside the limits (zero elsewhere)."""
    cost = pd.Series(0.0, index=bets.index)
    out = bets[bets.outside != 0]
    h = exact_hedges(out)
    rel = relative_cost(table, h.otm, h.days)
    value = np.where(np.isnan(h.value), np.where(out.outside > 0, out.upper, out.lower), h.value)
    cost.loc[h.index] = value * rel + h.futures.fillna(0).to_numpy()
    print(f"futures fee at a touch, on bet-hours outside: median {h.futures.median() * 100:.2f} points, "
          f"90th percentile {h.futures.quantile(0.9) * 100:.2f}")
    match = np.isclose(h.value, out.loc[h.index, "upper"], atol=1e-6) | (out.loc[h.index, "outside"] < 0)
    print(f"hedges rebuilt: {h.value.notna().sum():,} of {len(out):,}; "
          f"value matches the stored upper limit: {match[h.value.notna()].mean():.1%}")
    return cost.to_numpy()


def main():
    trades = option_trades()
    table = bucket_table(trades)
    table.to_csv(ROOT / "results" / f"hedge_cost_buckets{SUFFIX}.csv")
    coin = "Ethereum" if SUFFIX else "Bitcoin"
    print(f"{coin}: {len(trades):,} Deribit option trades used\n")
    print("Relative cost of buying out-of-the-money options (median), by distance from spot and days to expiry:")
    print(table.to_string(float_format=lambda v: f"{v:.3f}"))

    d = pooled_frame(months_ready(SUFFIX), SUFFIX)
    if not SUFFIX:
        d = d[d.month != DESIGN]
    spread, carry = parts(d)
    hedge = hedge_cost(d, table)
    out = d.outside != 0
    print(f"\nMeasured hedge cost on bet-hours outside the limits: median {np.median(hedge[out]) * 100:.2f} "
          f"points, mean {np.mean(hedge[out]) * 100:.2f} (the paper assumed {OPTION_COST * 100:.0f})")
    x = pd.DataFrame({"n": 1.0,
                      "assumed": (np.abs(d.outside) > d.cost).astype(float),
                      "measured": (np.abs(d.outside) > spread + hedge + FUNDING_RATE * carry).astype(float),
                      "measured_no_funding": (np.abs(d.outside) > spread + hedge).astype(float)})
    daily = daily_sums(x, d.H.dt.floor("D"), list(x.columns))
    ci = bootstrap(daily, lambda v: {"assumed 1-cent hedge cost": v.assumed / v.n,
                                     "measured hedge cost": v.measured / v.n,
                                     "measured hedge cost, no funding charge": v.measured_no_funding / v.n})
    ci.to_csv(ROOT / "results" / f"hedge_cost{SUFFIX}.csv")
    print("\nShare of bet-hours outside the limits after costs:")
    print(ci.to_string(float_format=lambda v: f"{v:.2%}"))


if __name__ == "__main__":
    main()
