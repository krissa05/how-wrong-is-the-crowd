"""Step 6b: a lower limit that also holds when the price can jump.

    python src/jump_bound.py          adds the column `lower_jump` to data/realistic.parquet

The lower limit of step 5 assumes the price cannot jump over the level. Without that
assumption only the digital part survives: if the coin closes beyond the level on some
option expiry before the bet ends, the level must have been crossed by then, however the
price got there. So the bet is worth at least the dearest such digital,

    reach:  P(touch) >= max over expiries t <= end of  P(S_t > B)
    dip:    P(touch) >= max over expiries t <= end of  P(S_t < B)

which holds in every model, with or without jumps. The upper limit already holds with jumps.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from compare import Smile
from period import data


def jump_lower(kind, S, B, end, smiles):
    """The jump-proof lower limit for one bet at one hour (S and B in the option market's units)."""
    reach, best = kind == "reach", 0.0
    for s in smiles:
        if s.expiry > end:
            continue
        b = B * s.forward / s.spot if reach else B          # same side of the funding basis as step 5
        if (b > S) != reach or not s.covers(b):
            continue
        p = s.above(b) if reach else 1 - s.above(b)
        best = max(best, p)
    return best


def add_column(path, surface_path):
    d = pd.read_parquet(path)
    s = pd.read_parquet(surface_path)
    s = s[(s.status == "ok") & s.time.isin(d.H.unique())]
    smiles = {h: [Smile.from_row(r) for _, r in g.iterrows()] for h, g in s.groupby("time")}
    out = np.zeros(len(d))
    for i, r in enumerate(d.itertuples()):
        sm = smiles[r.H]
        S = sm[0].spot
        out[i] = jump_lower(r.kind, S, r.level * S / r.spot, r.end, sm)    # Binance price -> option index
    d["lower_jump"] = np.minimum(out, d.lower)              # never above the no-jump limit
    d.to_parquet(path, index=False)
    below = d.market < d.lower - d.cost
    below_j = d.market < d.lower_jump - d.cost
    print(f"{len(d):,} bet-hours | below the lower limit after costs: {below.mean():.3%} "
          f"| below the jump-proof lower limit: {below_j.mean():.3%}")


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else data("realistic")
    add_column(path, data("surface"))
