"""Step 8: write the small files the dashboard reads (app_data/, a few MB, committed to git).

    python src/export_app_data.py              Bitcoin, into app_data/
    ASSET=eth python src/export_app_data.py    Ethereum, into app_data/eth/
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from period import ASSET, COIN, DESIGN, SUFFIX
from report_models import judge
from stats import month_path, months_ready, pooled_frame

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app_data" / ("" if ASSET == "btc" else ASSET)


def title(r, coin="Bitcoin"):
    verb = "reach" if r.kind == "reach" else "dip to"
    last = (r.end - pd.Timedelta("1min")).tz_convert("America/New_York")      # bets end at midnight in New York
    day = f"{last.day} {last:%b}"
    when = {"day": f"on {day}", "week": f"in the week to {day}", "month": f"in {last:%B}",
            "deadline": f"by {day} {last:%Y}"}[r.window]
    return f"Will {coin} {verb} ${r.level:,.0f} {when}?"


def numbers(d):
    return {"bet_hours": int(len(d)), "bets": int(d.condition_id.nunique()),
            "gap_simple_pts": float(100 * d.reported.abs().mean()),
            "certainly_real_pts": float(100 * d.real.abs().mean()),
            "outside_limits": float(d.outside_limits.mean()),
            "outside_models": float(d.outside_models.mean())}


def intervals(file):
    s = pd.read_csv(ROOT / "results" / file, index_col=[0, 1])
    return {f"{a} | {b}": [float(x) for x in s.loc[(a, b)]] for a, b in s.index}


def export():
    OUT.mkdir(exist_ok=True)
    hours, bets, summary = [], [], {}
    months = months_ready()
    for month in months:
        d = judge(pd.read_parquet(month_path(month)))
        d["month"] = month
        hours.append(d[["month", "condition_id", "H", "spot", "market", "lower", "upper", "band_low", "band_high",
                        "simple", "outside_limits", "outside_models"]])
        b = d.groupby("condition_id").agg(slug=("slug", "first"), kind=("kind", "first"), window=("window", "first"),
                                          level=("level", "first"), end=("end", "first"), winner=("winner", "first"),
                                          hours=("H", "size"), outside_models=("outside_models", "mean"),
                                          outside_limits=("outside_limits", "mean")).reset_index()
        b["month"] = month
        b["title"] = [title(r, COIN) for r in b.itertuples()]
        bets.append(b)
        file = f"statistics{'' if month == DESIGN else '_' + month}{SUFFIX}.csv"
        summary[month] = {**numbers(d), "intervals": intervals(file)}
    # all months together, and all but the design month (run `python src/stats.py pool` first)
    summary["all"] = {**numbers(pooled_frame(months)), "intervals": intervals(f"statistics_all{SUFFIX}.csv")}
    if SUFFIX:                              # no Ethereum month was used for design: all of them are held out
        summary["holdout"] = summary["all"]
    else:
        summary["holdout"] = {**numbers(pooled_frame([m for m in months if m != DESIGN])),
                              "intervals": intervals("statistics_holdout.csv")}
    h = pd.concat(hours, ignore_index=True)
    for c in ["spot", "market", "lower", "upper", "band_low", "band_high", "simple"]:
        h[c] = h[c].astype("float32")
    h[["band_low", "band_high"]] = h[["band_low", "band_high"]].clip(0, 1)
    h.to_parquet(OUT / "hours.parquet", index=False, compression="zstd")
    pd.concat(bets, ignore_index=True).to_parquet(OUT / "bets.parquet", index=False)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    print({f.name: f"{f.stat().st_size / 1e6:.2f} MB" for f in OUT.iterdir()})


if __name__ == "__main__":
    export()
