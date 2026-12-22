"""Write the small JSON files the web dashboard (web/) reads.

    python src/export_web.py               Bitcoin, into web/json/
    ASSET=eth python src/export_web.py     Ethereum, into web/json/eth/

hours_<month>.json   every bet-hour of every bet, as columns, for the bet explorer
bets.json            one row per bet
summary.json         headline numbers with 95% intervals (from app_data/)
insights.json        for each month, for all months and for the holdout months, the aggregate charts: ladder, breakdowns, daily trend, long shots, hit rates, model fits
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from period import ASSET, DESIGN, SUFFIX
from report_models import judge
from stats import month_path, months_ready, pooled_frame, signals, trades

ROOT = Path(__file__).resolve().parents[1]
SUB = "" if ASSET == "btc" else ASSET
APP, OUT = ROOT / "app_data" / SUB, ROOT / "web" / "json" / SUB
COLS = ["market", "lower", "upper", "band_low", "band_high", "simple", "full"]
PRICE_EDGES = [0, 2, 5, 10, 20, 35, 50, 65, 80, 90, 95, 98, 100.01]
WINDOW_ORDER = ["day", "week", "month", "deadline"]


def r(x, n=4):
    return None if x is None or pd.isna(x) else round(float(x), n)


def verdicts(d):
    """+1 priced above the realistic-model range (after costs), -1 below, 0 inside."""
    side = np.sign(d.band_gap).astype(int)
    return np.where(d.outside_models, side, 0)


def lens_shares(g):
    return {"off_simple": r(g.off_simple.mean(), 6), "off_bs": r(g.off_black_scholes.mean(), 6),
            "outside_models": r(g.outside_models.mean(), 6), "outside_limits": r(g.outside_limits.mean(), 6)}


def hit_rate(g):
    """Price against outcome for the settled bets in one price level: (average price, share that happened, bets).

    Each bet counts once, at its first hour in the level. Averaging over hours would not be fair:
    a bet that pays out stops trading at once, so its few hours would carry too much or too little weight."""
    first = g[g.winner.isin(["Yes", "No"])].sort_values("H").groupby("condition_id").head(1)
    if first.empty:
        return None, None, 0
    return float(first.market.mean()), float((first.winner == "Yes").mean()), len(first)


def insights(d, calib):
    d = d.assign(mid=(d.band_low + d.band_high) / 2, v=verdicts(d), date=d.H.dt.strftime("%Y-%m-%d"))
    out = {"ladder": lens_shares(d)}

    flagged = d[d.v != 0]
    out["direction"] = {"too_high": int((d.v > 0).sum()), "too_low": int((d.v < 0).sum()),
                        "inside": int((d.v == 0).sum())}

    out["trades"] = {rule: len(trades(d, s)) for rule, s in signals(d).items()}

    groups = []
    for (kind, window), g in d.groupby(["kind", "window"]):
        f = g[g.v != 0]
        groups.append({"kind": kind, "window": window, "bet_hours": len(g), "bets": int(g.condition_id.nunique()),
                       **lens_shares(g),
                       "too_high_share": r((f.v > 0).mean()) if len(f) else None,
                       "gap_pts": r(100 * g.reported.abs().mean(), 2),
                       "band_width": r(100 * (g.band_high - g.band_low).clip(lower=0).median(), 2),
                       "limit_width": r(100 * (g.upper - g.lower).median(), 2)})
    out["groups"] = sorted(groups, key=lambda x: (x["kind"], WINDOW_ORDER.index(x["window"])))

    daily = []
    for day, g in d.sort_values("H").groupby("date"):
        daily.append({"date": day, "bet_hours": len(g), "outside_models": r(g.outside_models.mean()),
                      "too_high": r((g.v > 0).mean()), "too_low": r((g.v < 0).mean()),
                      "gap_pts": r(100 * g.reported.abs().mean(), 2), "btc": r(g.spot.iloc[-1], 0),
                      "btc_low": r(g.spot.min(), 0), "btc_high": r(g.spot.max(), 0),
                      "vol": r(100 * g.atm_vol.median(), 1)})
    out["daily"] = daily

    # Long shots: by market price, how does the crowd compare with the models and with what happened?
    d["bucket"] = pd.cut(100 * d.market, PRICE_EDGES, right=False, labels=False)
    shots = []
    for b, g in d.groupby("bucket"):
        price, happened, settled = hit_rate(g)
        shots.append({"lo": PRICE_EDGES[int(b)], "hi": min(100, PRICE_EDGES[int(b) + 1]),
                      "bet_hours": len(g), "market": r(100 * g.market.mean(), 2),
                      "models": r(100 * g.mid.mean(), 2), "textbook": r(100 * g.simple.mean(), 2),
                      "too_high": r((g.v > 0).mean()), "too_low": r((g.v < 0).mean()),
                      "resolved_bets": settled, "first_price": r(None if price is None else 100 * price, 2),
                      "happened": r(happened)})
    out["longshots"] = shots

    gap = (100 * (d.market - d.mid)).clip(-12, 12)
    counts, edges = np.histogram(gap, bins=np.arange(-12, 12.5, 1))
    out["gap_histogram"] = [{"lo": float(a), "hi": float(b), "n": int(c)} for a, b, c in zip(edges[:-1], edges[1:], counts)]

    fit = calib[["heston_fit_rmse", "bates_fit_rmse", "localvol_mc_rmse"]].dropna()
    out["model_fit"] = [{"model": m, "median": r(100 * fit[c].median(), 2), "p90": r(100 * fit[c].quantile(0.9), 2)}
                        for m, c in [("Heston", "heston_fit_rmse"), ("Bates", "bates_fit_rmse"),
                                     ("Local volatility", "localvol_mc_rmse")]]
    out["models_inside_limits"] = r(d.models_inside_limits.mean())
    out["resolved"] = {"bets": int(d[d.winner.isin(["Yes", "No"])].condition_id.nunique()),
                       "happened": int(d[d.winner == "Yes"].condition_id.nunique())}
    return out, d


def calibration(month):
    p = month_path(month)
    return p.with_name(p.name.replace("realistic", "calibration"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text((APP / "summary.json").read_text())
    bets = pd.read_parquet(APP / "bets.parquet")
    b = bets.assign(end=bets.end.dt.strftime("%Y-%m-%dT%H:%MZ"), winner=bets.winner.fillna(""))
    b = b[["condition_id", "month", "kind", "window", "level", "end", "winner", "hours",
           "outside_models", "outside_limits", "title"]].round({"outside_models": 4, "outside_limits": 4})
    (OUT / "bets.json").write_text(json.dumps(b.to_dict("records"), separators=(",", ":")))

    every = {}
    months = months_ready()
    fits = {m: pd.read_parquet(calibration(m)) for m in months}
    pools = {"all": months, "holdout": months if SUFFIX else [m for m in months if m != DESIGN]}
    for name, ms in pools.items():
        d = pooled_frame(ms)
        d[["band_low", "band_high"]] = d[["band_low", "band_high"]].clip(0, 1)
        every[name], _ = insights(d, pd.concat([fits[m] for m in ms], ignore_index=True))
    for month in months:
        d = judge(pd.read_parquet(month_path(month)))
        d[["band_low", "band_high"]] = d[["band_low", "band_high"]].clip(0, 1)
        every[month], d = insights(d, fits[month])
        series = {}
        for cid, h in d.sort_values("H").groupby("condition_id"):
            series[cid] = {
                "t": ((h.H - pd.Timestamp(0, tz="UTC")) // pd.Timedelta(hours=1)).tolist(),  # hours since 1970
                "spot": h.spot.round(0).astype(int).tolist(),
                "v": h.v.astype(int).tolist(),
                "l": h.outside_limits.astype(int).tolist(),
                **{c: [None if pd.isna(x) else x for x in (100 * h[c].astype(float)).round(2)] for c in COLS},
            }
        (OUT / f"hours_{month}.json").write_text(json.dumps(series, separators=(",", ":"), allow_nan=False))
    (OUT / "insights.json").write_text(json.dumps(every, separators=(",", ":"), allow_nan=False))
    for f in sorted(OUT.iterdir()):
        print(f.name, round(f.stat().st_size / 1e6, 2), "MB")


if __name__ == "__main__":
    main()
