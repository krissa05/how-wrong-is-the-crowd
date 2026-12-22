"""Check the parsed contracts against what the coin actually did.

    python src/validate_contracts.py

Uses Binance one-minute candles. If a level, start or end were wrong, the winner we
work out from prices would disagree with the winner the platform recorded.

Settlement rules this confirms:
  above       closing price of the minute that finishes at `end`, strictly above the level
  reach, dip  any minute's high (low) at or beyond the level, from `start` up to `end`
"""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd

from download_data import get_json, save

ROOT = Path(__file__).resolve().parents[1]
from period import BINANCE, FIRST as _F, NEXT as _N, candles_path, data

FIRST = dt.datetime(_F.year, _F.month, _F.day, tzinfo=dt.timezone.utc) - dt.timedelta(days=7)
LAST = dt.datetime(_N.year, _N.month, _N.day, tzinfo=dt.timezone.utc) + dt.timedelta(days=5, hours=12)


def candles():
    path = candles_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        rows, t = [], int(FIRST.timestamp() * 1000)
        while t < LAST.timestamp() * 1000:
            rows += get_json(f"https://data-api.binance.vision/api/v3/klines?symbol={BINANCE}&interval=1m"
                             f"&startTime={t}&limit=1000")
            t = rows[-1][0] + 60_000
        df = pd.DataFrame([r[:5] for r in rows], columns=["time", "open", "high", "low", "close"])
        df["time"] = pd.to_datetime(df.time, unit="ms", utc=True)
        for col in ("open", "high", "low", "close"):
            df[col] = df[col].astype(float)
        save(df, path)
    df = pd.read_parquet(path).set_index("time")
    if (df.index.to_series().diff().dropna() != pd.Timedelta("1min")).any():
        sys.exit("candles have missing or repeated minutes")
    return df


def outcome(c, px):
    """Would this bet pay out, judging only from prices?"""
    if c.kind == "above":
        return px.close[c.end - pd.Timedelta("1min")] > c.level
    w = px[(px.index >= c.start) & (px.index < c.end)]
    return w.high.max() >= c.level if c.kind == "reach" else w.low.min() <= c.level


if __name__ == "__main__":
    px, all_ = candles(), pd.read_parquet(data("contracts"))
    finished = all_.winner.isin(["Yes", "No"]) & (all_.end <= px.index.max())
    covered = all_.end > px.index.min()
    covered &= (all_.kind == "above") | (all_.start >= px.index.min())     # needs the whole window
    c = all_[finished & covered]
    agree = c.apply(lambda r: outcome(r, px), axis=1) == (c.winner == "Yes")
    print(f"tested {len(c):,} of {len(all_):,} contracts "
          f"(the rest are unresolved or their window is not fully covered)")
    print(pd.DataFrame({"agree": agree.groupby(c.kind).sum(), "tested": agree.groupby(c.kind).size()}).to_string())
    if not agree.all():
        print(c[~agree][["slug", "winner"]].to_string())
        sys.exit(1)
    print("every tested contract matches its recorded winner")
