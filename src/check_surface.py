"""Check the volatility surface.

    python src/check_surface.py

1. How often did each expiry fit?  2. Is there arbitrage left?
3. Out of sample: predict the volatility of option trades made in the NEXT hour,
   which the fit never saw, and compare with guessing one flat volatility per expiry.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from surface import MAX_RMSE, PARAMS, butterfly, load_trades, svi
from period import data

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    s = pd.read_parquet(data("surface"))
    s["days"] = pd.cut(s["T"] * 365, [0, 3, 7, 14, 31, 92, 400], labels=["1-3", "3-7", "7-14", "14-31", "31-92", "92+"])
    print("Share of fits accepted, by days to expiry")
    print((s.assign(ok=s.status == "ok").groupby("days", observed=True).ok.agg(["mean", "size"])).round(3).to_string())
    hours = pd.date_range(s.time.min(), s.time.max(), freq="h")
    ok = s[s.status == "ok"].copy()
    per_hour = ok.groupby("time").size().reindex(hours, fill_value=0)
    print(f"\nhours {len(hours)}, with no usable expiry {(per_hour == 0).sum()}, usable expiries per hour: "
          f"min {per_hour.min()}, median {per_hour.median():.0f}")

    # independent arbitrage check on a much finer grid than the fit used, inside the traded strikes
    worst = min(butterfly(r[PARAMS].values.astype(float), np.linspace(r.k_min, r.k_max, 1000)).min() for _, r in ok.iterrows())
    crossed = pairs = 0
    for _, g in ok.sort_values("T").groupby("time"):
        g = list(g.itertuples())
        for a, b in zip(g, g[1:]):
            lo, hi = max(a.k_min, b.k_min), min(a.k_max, b.k_max)
            if hi > lo:
                x = np.linspace(lo, hi, 500)
                wa, wb = svi([getattr(a, p) for p in PARAMS], x), svi([getattr(b, p) for p in PARAMS], x)
                pairs += 1
                crossed += ((wb - wa) / wa).min() < -0.01
    print(f"lowest butterfly value {worst:.4f} (should be >= 0); calendar crossings {crossed} of {pairs} pairs")

    t = load_trades()
    t["hour"] = t.time.dt.floor("h")
    key = ok.assign(hour=ok.time.astype("datetime64[ms, UTC]"), expiry=ok.expiry.astype("datetime64[ms, UTC]"))
    m = t.merge(key[["hour", "expiry", "T", "spot", "forward", "k_min", "k_max", *PARAMS]], on=["hour", "expiry"])
    m["k"] = np.log(m.strike / (m.index_price * m.forward / m.spot))
    m = m[np.where(m.is_call, m.k >= 0, m.k < 0)]
    inside = m.k.between(m.k_min, m.k_max)
    print(f"\nOut of sample: {len(m):,} trades in the following hour; {inside.mean():.1%} inside the fitted strike range")
    m = m[inside].copy()
    a, b, rho, mm, sg = (m[p] for p in PARAMS)
    vol = lambda k: np.sqrt(np.maximum(a + b * (rho * (k - mm) + np.sqrt((k - mm) ** 2 + sg ** 2)), 1e-9) / m["T"])
    m["svi"], m["flat"] = vol(m.k) - m.iv, vol(0) - m.iv
    m["days"] = pd.cut(m["T"] * 365, [0, 3, 7, 14, 31, 92, 400], labels=["1-3", "3-7", "7-14", "14-31", "31-92", "92+"])
    summary = m.groupby("days", observed=True).apply(lambda g: pd.Series({
        "trades": len(g), "svi median error": g.svi.abs().median() * 100, "flat median error": g.flat.abs().median() * 100,
        "svi bias": g.svi.median() * 100}))
    print(summary.round(2).to_string())
    print(f"overall median error (volatility points): SVI {m.svi.abs().median() * 100:.2f}, flat {m.flat.abs().median() * 100:.2f}; "
          f"90th percentile SVI {m.svi.abs().quantile(.9) * 100:.2f}")
