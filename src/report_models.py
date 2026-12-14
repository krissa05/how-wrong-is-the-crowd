"""Step 6 report: three ways of judging the same prices.

    python src/report_models.py [data/realistic.parquet]

For each bet-hour, is the market price further than its trading costs from
  1. the model-free limits           (any model with continuous prices)
  2. the band of realistic models    (lowest to highest of Heston, Bates and local volatility)
  3. Black-Scholes                   (the full touch price at the barrier's volatility)
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from compare import FUNDING_RATE, OPTION_COST
from realistic import PATHS
from period import data, result

ROOT = Path(__file__).resolve().parents[1]
MODELS = ["heston", "bates", "localvol"]


def directional_cost(d, reference):
    """Costs of trading against `reference`: spread + options + interest on the cash a bet locks up.
    If the market is above the reference you buy "No" (locking 1 - market), otherwise "Yes" (market)."""
    step5_locked = np.where(d.market > d.upper, 1 - d.market, d.market)
    spread = d.cost - OPTION_COST - FUNDING_RATE * d.tau * step5_locked        # undo step 5's direction
    locked = np.where(d.market > reference, 1 - d.market, d.market)
    return spread + OPTION_COST + FUNDING_RATE * d.tau * locked


def judge(d):
    d = d.dropna(subset=MODELS)                                  # only bet-hours the models priced
    p = d[MODELS]
    se = np.sqrt(p.clip(0.001, 0.999) * (1 - p.clip(0.001, 0.999)) / PATHS).max(axis=1)   # simulation noise
    d = d.assign(band_low=p.min(axis=1) - 2 * se, band_high=p.max(axis=1) + 2 * se)
    d["band_gap"] = d.market - d.market.clip(d.band_low, d.band_high)
    d["outside_limits"] = d.real != 0
    band_ref = d.market.clip(d.band_low, d.band_high)
    d["outside_models"] = d.band_gap.abs() > directional_cost(d, band_ref)
    d["off_black_scholes"] = (d.market - d.full).abs() > directional_cost(d, d.full)
    d["off_simple"] = (d.market - d.simple).abs() > directional_cost(d, d.simple)
    d["models_inside_limits"] = ((p.ge(d.lower - 2 * se, axis=0)) & (p.le(d.upper + 2 * se, axis=0))).all(axis=1)
    return d


def table(d):
    def stats(g):
        return pd.Series({"bet-hours": len(g),
                          "off simple formula": g.off_simple.mean(),
                          "off Black-Scholes": g.off_black_scholes.mean(),
                          "outside realistic models": g.outside_models.mean(),
                          "outside model-free limits": g.outside_limits.mean(),
                          "band width (pts)": 100 * (g.band_high - g.band_low).median(),
                          "limit width (pts)": 100 * (g.upper - g.lower).median()})
    t = d.groupby(["kind", "window"]).apply(stats)
    t.loc[("all", "all"), :] = stats(d)
    return t


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else data("realistic")
    d = judge(pd.read_parquet(path))
    t = table(d)
    pd.set_option("display.width", 220)
    fmt = t.copy()
    for c in ["off simple formula", "off Black-Scholes", "outside realistic models", "outside model-free limits"]:
        fmt[c] = (100 * fmt[c]).map("{:.1f}%".format)
    print(fmt.round(1).to_string())
    print(f"\nmodel prices inside the model-free limits: {d.models_inside_limits.mean():.1%}")
    print("which direction are prices outside the realistic band?",
          (np.sign(d.band_gap[d.outside_models])).map({1: "market too high", -1: "market too low"}).value_counts().to_dict())
    cal = pd.read_parquet(path.with_name(path.name.replace("realistic", "calibration", 1)))
    print("\nfit to options, volatility points (median / 90th percentile)")
    for m in MODELS:
        for kind in ("fit", "mc"):
            col = cal[f"{m}_{kind}_rmse"].dropna() * 100
            if len(col):
                print(f"  {m:9s} {kind:3s} {col.median():.2f} / {col.quantile(.9):.2f}")
    if "trial" not in path.name:
        (ROOT / "results").mkdir(exist_ok=True)
        t.to_csv(result("models"), float_format="%.4f")
