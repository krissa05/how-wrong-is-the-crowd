"""Step 8: write the small files the dashboard reads (app_data/, a few MB, committed to git).

    python src/export_app_data.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from report_models import judge

ROOT = Path(__file__).resolve().parents[1]
MONTHS = {"2026-03": "realistic.parquet", "2026-02": "realistic_2026-02.parquet"}
OUT = ROOT / "app_data"


def title(r):
    verb = "reach" if r.kind == "reach" else "dip to"
    when = {"day": f"on {r.end:%d %b}", "week": f"in the week to {r.end:%d %b}",
            "month": f"in {(r.end - pd.Timedelta('1D')):%B}", "deadline": f"by {r.end:%d %b %Y}"}[r.window]
    return f"Will Bitcoin {verb} ${r.level:,.0f} {when}?"


def export():
    OUT.mkdir(exist_ok=True)
    hours, bets, summary = [], [], {}
    for month, name in MONTHS.items():
        d = judge(pd.read_parquet(ROOT / "data" / name))
        d["month"] = month
        hours.append(d[["month", "condition_id", "H", "spot", "market", "lower", "upper", "band_low", "band_high",
                        "simple", "outside_limits", "outside_models"]])
        b = d.groupby("condition_id").agg(slug=("slug", "first"), kind=("kind", "first"), window=("window", "first"),
                                          level=("level", "first"), end=("end", "first"), winner=("winner", "first"),
                                          hours=("H", "size"), outside_models=("outside_models", "mean"),
                                          outside_limits=("outside_limits", "mean")).reset_index()
        b["month"] = month
        b["title"] = [title(r) for r in b.itertuples()]
        bets.append(b)
        summary[month] = {"bet_hours": int(len(d)), "bets": int(d.condition_id.nunique()),
                          "gap_simple_pts": float(100 * d.reported.abs().mean()),
                          "certainly_real_pts": float(100 * d.real.abs().mean()),
                          "outside_limits": float(d.outside_limits.mean()),
                          "outside_models": float(d.outside_models.mean())}
    h = pd.concat(hours, ignore_index=True)
    for c in ["spot", "market", "lower", "upper", "band_low", "band_high", "simple"]:
        h[c] = h[c].astype("float32")
    h[["band_low", "band_high"]] = h[["band_low", "band_high"]].clip(0, 1)
    h.to_parquet(OUT / "hours.parquet", index=False, compression="zstd")
    pd.concat(bets, ignore_index=True).to_parquet(OUT / "bets.parquet", index=False)
    stats = {m: pd.read_csv(ROOT / "results" / f, index_col=[0, 1]) for m, f in
             [("2026-03", "statistics.csv"), ("2026-02", "statistics_2026-02.csv")]}
    for m, s in stats.items():
        summary[m]["intervals"] = {f"{a} | {b}": [float(x) for x in s.loc[(a, b)]] for a, b in s.index}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1))
    print({f.name: f"{f.stat().st_size / 1e6:.2f} MB" for f in OUT.iterdir()})


if __name__ == "__main__":
    export()
