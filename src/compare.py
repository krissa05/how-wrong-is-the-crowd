"""Step 5: compare every touch bet with its model-free limits, and split the gap.

    python src/compare.py          builds data/comparison.parquet and results/

For each bet and each hour H we use only what was known at H:
  market price   average of the bet's last 10 orders in the hour before H
  options        the volatility surface fitted at H (trades before H only)
  coin price     the last one-minute close before H; bets already hit are dropped

Then, following the handbook,
  market - simple  =  (market - clipped)  +  (clipped - simple)
  "reported"          "certainly real"       "could be model error"
where `clipped` is the market price moved to the nearest limit if it lies outside.
"""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from pricing import call, put, touch_black_scholes, touch_lower, touch_reflection, touch_upper
from surface import PARAMS, YEAR, svi
from period import COIN, NAME, TAG, candles_path, daily_files, data, polymarket_days, result

ROOT = Path(__file__).resolve().parents[1]
LAST_ORDERS = 10
OPTION_COST = 0.01        # rough cost of trading the hedging options, in probability points
FUNDING_RATE = 0.04       # a bet ties up cash until it settles; this is what that cash could earn
MIN_ORDERS = 3            # one or two orders in an hour are not a reliable price


# --- One expiry's smile -----------------------------------------------------

@dataclass
class Smile:
    expiry: pd.Timestamp
    T: float
    forward: float
    spot: float
    params: np.ndarray
    k_min: float
    k_max: float
    strikes: np.ndarray

    @classmethod
    def from_row(cls, r):
        F = r.forward
        strikes = np.array([K for K in r.strikes if r.k_min - 0.01 <= np.log(K / F) <= r.k_max + 0.01])
        return cls(r.expiry, r["T"], F, r.spot, r[PARAMS].to_numpy(float), r.k_min, r.k_max, strikes)

    def vol(self, K):
        k = np.clip(np.log(K / self.forward), self.k_min, self.k_max)     # never extrapolate the smile
        return float(np.sqrt(max(svi(self.params, k), 1e-12) / self.T))

    def C(self, K):
        return float(call(self.forward, K, self.T, self.vol(K)))

    def P(self, K):
        return float(put(self.forward, K, self.T, self.vol(K)))

    def above(self, K):
        h = 1e-4 * K
        return float(np.clip((self.C(K - h) - self.C(K + h)) / (2 * h), 0, 1))

    def covers(self, K):
        return self.k_min <= np.log(K / self.forward) <= self.k_max


# --- Prices and limits for one bet at one moment ----------------------------

def price_touch(kind, S, B, tau, end, smiles):
    """Simple formula, full touch price and both limits for a reach or dip bet.

    S and B are in the option market's units. `smiles` are the usable expiries at this hour.
    Options expiring at or after the bet's end give the upper limit; those expiring before give
    the lower limit. The forward sits above spot by the funding cost, so the barrier is moved to
    B * forward / spot on the side where that keeps the limit valid (see README).
    """
    after = [s for s in smiles if s.expiry >= end]
    before = [s for s in smiles if s.expiry <= end]
    up_s = min(after, key=lambda s: s.expiry) if after else None
    lo_s = max(before, key=lambda s: s.expiry) if before else None
    reach = kind == "reach"

    upper = 1.0
    if up_s is not None:
        b = B if reach else B * up_s.forward / up_s.spot
        if (b > S) == reach:
            upper = touch_upper(S, b, up_s.strikes, up_s.C, up_s.P).value

    lower = 0.0
    if lo_s is not None:
        b = B * lo_s.forward / lo_s.spot if reach else B
        if (b > S) == reach and lo_s.covers(b):
            lower = touch_lower(S, b, lo_s.strikes, lo_s.C, lo_s.P, lo_s.above).value

    near = min(smiles, key=lambda s: abs(s.expiry - end))
    atm = near.vol(near.forward)
    return dict(simple=float(touch_reflection(S, B, tau, atm)),
                full=float(touch_black_scholes(S, B, tau, near.vol(B))),
                lower=lower, upper=max(upper, lower), atm_vol=atm,
                upper_expiry=up_s.expiry if up_s is not None else pd.NaT,
                lower_expiry=lo_s.expiry if lo_s is not None else pd.NaT)


def decompose(market, simple, lower, upper, cost):
    """Split market - simple into a part outside the limits (after costs) and the rest."""
    clipped = np.clip(market, lower, upper)
    outside = market - clipped
    real = np.sign(outside) * np.maximum(np.abs(outside) - cost, 0)
    return pd.DataFrame({"reported": market - simple, "real": real, "model": market - simple - real,
                         "outside": outside})


# --- Market data ------------------------------------------------------------

def orders(files, ids):
    """One row per order. A taker order filled by several makers appears as several rows."""
    cols = ["condition_id", "block_timestamp", "taker", "D", "p_event", "usdc_amount"]
    t = pd.concat([pd.read_parquet(f, columns=cols) for f in files], ignore_index=True)
    t = t[t.condition_id.isin(ids)]
    t["value"] = t.p_event * t.usdc_amount
    o = t.groupby(["condition_id", "block_timestamp", "taker", "D"], as_index=False)[["value", "usdc_amount"]].sum()
    o["price"] = o.value / o.usdc_amount
    o["time"] = pd.to_datetime(o.block_timestamp, unit="s", utc=True)
    return o[["condition_id", "time", "D", "price"]].sort_values("time", kind="stable")


def hourly_market(o):
    """For each bet and hour H: average of the last 10 orders in [H - 1h, H), and a spread estimate."""
    o = o.assign(H=o.time.dt.floor("h") + pd.Timedelta("1h"))
    g = o.groupby(["condition_id", "H"])
    last = g.tail(LAST_ORDERS).groupby(["condition_id", "H"]).price.agg(market="mean", orders="size")
    side = o.groupby(["condition_id", "H", "D"]).price.mean().unstack().reindex(columns=[1, -1])
    last["half_spread"] = ((side[1] - side[-1]) / 2).clip(lower=0)      # buyers pay more than sellers get
    return last.reset_index()


def compare(contracts, market, candles, surface):
    """One row per bet and hour, with prices, limits and the split."""
    smiles = {h: [Smile.from_row(r) for _, r in g.iterrows()]
              for h, g in surface[surface.status == "ok"].groupby("time")}
    first = candles.index[0]
    rows = []
    for c in contracts.itertuples():
        m = market[(market.condition_id == c.condition_id) & (market.H > c.start) & (market.H < c.end)]
        if m.empty:
            continue
        window = candles.loc[max(c.start, first):c.end - pd.Timedelta("1min")]
        extreme = window.high.cummax() if c.kind == "reach" else window.low.cummin()
        for r in m.itertuples():
            before = r.H - pd.Timedelta("1min")
            if r.H not in smiles or before not in extreme.index:
                continue
            seen = extreme[before]
            if (seen >= c.level) if c.kind == "reach" else (seen <= c.level):
                continue                                           # already decided
            sm = smiles[r.H]
            scale = sm[0].spot / candles.close[before]             # Binance price -> option index
            tau = (c.end - r.H).total_seconds() / YEAR
            p = price_touch(c.kind, sm[0].spot, c.level * scale, tau, c.end, sm)
            rows.append(dict(condition_id=c.condition_id, slug=c.slug, kind=c.kind, window=c.window, level=c.level,
                             H=r.H, spot=candles.close[before], tau=tau, market=r.market, orders=r.orders,
                             half_spread=r.half_spread, partial_history=c.start < first, winner=c.winner, **p))
    out = pd.DataFrame(rows)
    spread = out.half_spread.fillna(out.groupby("condition_id").half_spread.transform("median"))
    # to exploit a price above the upper limit you buy "No" at 1 - market and wait; below the lower, "Yes" at market
    locked = np.where(out.market > out.upper, 1 - out.market, out.market)
    out["cost"] = spread.fillna(out.half_spread.median()) + OPTION_COST + FUNDING_RATE * out.tau * locked
    return pd.concat([out, decompose(out.market, out.simple, out.lower, out.upper, out.cost)], axis=1)


# --- Report -----------------------------------------------------------------

def summarise(d):
    def stats(g):
        return pd.Series({
            "observations": len(g), "bets": g.condition_id.nunique(),
            "mean |reported| (pts)": 100 * g.reported.abs().mean(),
            "mean |real| (pts)": 100 * g.real.abs().mean(),
            "share real": g.real.abs().sum() / g.reported.abs().sum(),
            "outside limits": (g.outside != 0).mean(), "outside after costs": (g.real != 0).mean(),
            "median width (pts)": 100 * (g.upper - g.lower).median()})
    table = d.groupby(["kind", "window"]).apply(stats)
    table.loc[("all", "all"), :] = stats(d)
    return table


def headline_chart(table, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t = table.drop(("all", "all")).sort_values("mean |reported| (pts)")
    labels = [f"{k}, {w} (n={int(n):,})" for (k, w), n in zip(t.index, t.observations)]
    real, total = t["mean |real| (pts)"], t["mean |reported| (pts)"]
    fig, ax = plt.subplots(figsize=(7.5, 0.5 * len(t) + 1.4), dpi=150)
    gap = dict(edgecolor="white", linewidth=2, height=0.6)                # 2px gap between segments
    ax.barh(labels, total - real, color="#3F7FD9", label="could be model error", **gap)
    ax.barh(labels, real, left=total - real, color="#D1603D", label="certainly real (after costs)", **gap)
    for y, tot in enumerate(total):
        ax.text(tot + 0.15, y, f"{tot:.1f}", va="center", fontsize=8, color="#333")
    ax.grid(axis="x", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, labelsize=8)
    ax.set_xlabel("Average gap from the simple formula (probability points)")
    every = table.loc[("all", "all")]
    ax.set_title("How much of the reported mispricing is provably real?", loc="left", fontsize=11, pad=22)
    ax.text(0, 1.02, f"{COIN} touch bets, {NAME}. Certainly real: {every['mean |real| (pts)']:.3f} of "
            f"{every['mean |reported| (pts)']:.1f} points on average, too small to see.",
            transform=ax.transAxes, fontsize=8, color="#555")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    ax.set_xlim(0, total.max() * 1.25)
    fig.tight_layout()
    fig.savefig(path)


if __name__ == "__main__":
    contracts = pd.read_parquet(data("contracts"))
    contracts = contracts[contracts.kind.isin(["reach", "dip"]) & contracts.start.notna()
                          | contracts.window.eq("deadline")].copy()
    contracts["start"] = contracts.start.fillna(contracts.opens_at)          # deadline bets count from listing
    candles = pd.read_parquet(candles_path()).set_index("time")
    surface = pd.read_parquet(data("surface"))
    o = orders([f for f in daily_files("polymarket", polymarket_days()) if f.exists()], set(contracts.condition_id))
    d = compare(contracts, hourly_market(o), candles, surface)
    d.to_parquet(data("comparison"), index=False)
    thin = d.orders < MIN_ORDERS
    print(f"dropped {thin.sum():,} of {len(d):,} bet-hours with fewer than {MIN_ORDERS} orders")
    d = d[~thin]

    (ROOT / "results").mkdir(exist_ok=True)
    table = summarise(d)
    table.to_csv(result("decomposition"), float_format="%.4f")
    headline_chart(table, ROOT / "docs" / f"headline{TAG}.png")
    pd.set_option("display.width", 200)
    print(table.round(3).to_string())
    print("\nSensitivity: share of observations outside the limits by more than an extra cost")
    for extra in (0, 0.01, 0.02, 0.05):
        print(f"  +{extra:.2f}: {(np.abs(d.outside) > d.cost + extra).mean():.2%}")
