"""Write the small JSON files the static web dashboard (web/) reads, from app_data/."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
APP, OUT = ROOT / "app_data", ROOT / "web" / "data"
COLS = ["market", "lower", "upper", "band_low", "band_high", "simple"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    hours = pd.read_parquet(APP / "hours.parquet")
    bets = pd.read_parquet(APP / "bets.parquet")
    (OUT / "summary.json").write_text((APP / "summary.json").read_text())
    b = bets.assign(end=bets.end.dt.strftime("%Y-%m-%dT%H:%MZ"), winner=bets.winner.fillna(""))
    b = b[["condition_id", "month", "kind", "window", "level", "winner", "hours", "outside_models", "outside_limits", "title"]]
    b = b.round({"outside_models": 4, "outside_limits": 4})
    (OUT / "bets.json").write_text(json.dumps(b.to_dict("records"), separators=(",", ":")))
    for month, g in hours.groupby("month"):
        series = {}
        for cid, h in g.sort_values("H").groupby("condition_id"):
            series[cid] = {
                "t": ((h.H - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(hours=1)).tolist(),  # hours since 1970
                "spot": h.spot.round(0).astype(int).tolist(),
                **{c: [None if pd.isna(v) else v for v in (100 * h[c].astype(float)).round(2)] for c in COLS},
            }
        (OUT / f"hours_{month}.json").write_text(json.dumps(series, separators=(",", ":"), allow_nan=False))
    for f in sorted(OUT.iterdir()):
        print(f.name, round(f.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
