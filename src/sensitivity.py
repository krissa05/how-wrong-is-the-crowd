"""How much does the main result depend on the cost assumptions?

The paper counts a price as outside the model-free limits only after three costs: half the Polymarket
spread, OPTION_COST to trade the hedge, and FUNDING_RATE a year on the cash locked until settlement.
This script recomputes the share of bet-hours outside the limits for other values of each cost, from
the saved bet-hours, without rerunning any model. It writes results/sensitivity{_eth}.csv.

    python src/sensitivity.py            # Bitcoin, holdout months
    ASSET=eth python src/sensitivity.py  # Ethereum, all months
"""
import numpy as np
import pandas as pd

from compare import FUNDING_RATE, OPTION_COST
from period import DESIGN, SUFFIX
from stats import ROOT, bootstrap, daily_sums, months_ready, pooled_frame

SPREAD_SCALES = (0, 0.5, 1, 2)
OPTION_COSTS = (0, 0.005, 0.01, 0.02)
FUNDING_RATES = (0, 0.04, 0.08)


def parts(d):
    """Split each bet-hour's cost back into its three pieces."""
    locked = np.where(d.market > d.upper, 1 - d.market, d.market)
    carry = d.tau * locked
    spread = d.cost - OPTION_COST - FUNDING_RATE * carry
    return spread.clip(lower=0), carry


def outside_share(d, spread, carry, s, o, f):
    return (np.abs(d.outside) > s * spread + o + f * carry).mean()


def table(d):
    spread, carry = parts(d)
    rows = []
    for s in SPREAD_SCALES:
        for o in OPTION_COSTS:
            for f in FUNDING_RATES:
                rows.append(dict(spread_scale=s, option_cost=o, funding_rate=f,
                                 outside=outside_share(d, spread, carry, s, o, f)))
    t = pd.DataFrame(rows)
    # how far from the paper's costs the answer could move: the extreme rows, with block-bootstrap intervals
    x = pd.DataFrame({"n": 1.0,
                      "paper": (np.abs(d.outside) > d.cost).astype(float),
                      "spread_only": (np.abs(d.outside) > spread).astype(float),
                      "none": (d.outside != 0).astype(float),
                      "below_lower": (d.outside < 0).astype(float),
                      "above_upper": (d.outside > 0).astype(float)})
    daily = daily_sums(x, d.H.dt.floor("D"), list(x.columns))
    ci = bootstrap(daily, lambda v: {"paper's costs": v.paper / v.n,
                                     "spread only (no hedge or funding cost)": v.spread_only / v.n,
                                     "no costs at all": v.none / v.n,
                                     "no costs, below the lower limit": v.below_lower / v.n,
                                     "no costs, above the upper limit": v.above_upper / v.n})
    return t, ci


def break_even(d):
    """The single factor on all three costs at which the share outside first reaches 1%, 2% and 5%."""
    spread, carry = parts(d)
    base = spread + OPTION_COST + FUNDING_RATE * carry
    ratio = np.abs(d.outside) / base.where(base > 0)
    ratio = ratio[np.abs(d.outside) > 0].fillna(np.inf)
    n = len(d)
    out = {}
    for target in (0.01, 0.02, 0.05):
        k = int(np.ceil(target * n))
        out[target] = np.sort(ratio.values)[::-1][k - 1] if k <= len(ratio) else 0.0
    return out


def main():
    d = pooled_frame(months_ready(SUFFIX), SUFFIX)
    if not SUFFIX:
        d = d[d.month != DESIGN]
    t, ci = table(d)
    t.to_csv(ROOT / "results" / f"sensitivity{SUFFIX}.csv", index=False)
    ci.to_csv(ROOT / "results" / f"sensitivity_ci{SUFFIX}.csv")
    coin = "Ethereum, all months" if SUFFIX else "Bitcoin, holdout months"
    print(f"{coin}: {len(d):,} bet-hours\n")
    print(ci.to_string(float_format=lambda v: f"{v:.2%}"))
    print("\nShare outside the limits, by cost assumption (spread scale x option cost, funding 4%):")
    p = t[t.funding_rate == 0.04].pivot(index="spread_scale", columns="option_cost", values="outside")
    print(p.to_string(float_format=lambda v: f"{v:.2%}"))
    print("\nFunding rate alone (spread x1, option cost 1c):")
    print(t[(t.spread_scale == 1) & (t.option_cost == 0.01)][["funding_rate", "outside"]].to_string(
        index=False, float_format=lambda v: f"{v:.4f}"))
    print("\nThe share outside reaches each level when every cost is scaled by:")
    for target, k in break_even(d).items():
        print(f"  {target:.0%}: x{k:.2f}")


if __name__ == "__main__":
    main()
