"""Step 6: price every bet-hour with Heston, Bates and local volatility.

    python src/realistic.py          builds data/realistic.parquet and data/calibration.parquet

Each hour, all three models are fitted to the same volatility surface as step 5, then one
Monte Carlo run per model prices every touch bet traded that hour. We also re-price the
target options from the same simulated paths, which checks the simulation as well as the fit.
"""
import os
import sys

os.environ.setdefault("OMP_NUM_THREADS", "1")          # one thread per worker: 8 workers already fill the CPU
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from compare import MIN_ORDERS, Smile
from models import LocalVol, fit, simulate, targets, time_grid
from pricing import implied_vol
from surface import YEAR

ROOT = Path(__file__).resolve().parents[1]
PATHS = 32768
MODELS = ("heston", "bates", "localvol")

_smiles, _bets, _last = None, None, {}


def _start(smiles, bets):
    global _smiles, _bets
    _smiles, _bets = smiles, bets


def carry_rate(smiles):
    """Funding rate implied by the forward closest to 30 days out."""
    s = min(smiles, key=lambda s: abs(s.T - 30 / 365))
    return float(np.log(s.forward / s.spot) / s.T)


def price_hour(H, smiles, bets, warm=None):
    """Fit three models at hour H and price the given bets. Returns (bet prices, fit report)."""
    warm = warm or {}
    tgts = targets(smiles)
    c = carry_rate(smiles)
    S0 = smiles[0].spot
    ends = np.array([(e - H).total_seconds() / YEAR for e in bets.end])
    logs = np.log(bets.level.to_numpy() * S0 / bets.spot.to_numpy() / S0)   # Binance -> option index, as in step 5
    expiries = [T for T, _, _ in tgts if T <= max(ends.max(), tgts[0][0])]
    record = np.unique(np.round(np.concatenate([ends, expiries]), 10))
    grid = time_grid(record.max(), record)
    out, report = {}, {"time": H, "carry": c}
    for m in MODELS:
        if m == "localvol":
            params, rmse = LocalVol(smiles), np.nan
        else:
            params, rmse = fit(m, tgts, warm.get(m))
            warm[m] = params["shared"]
            report[f"{m}_params"] = params["shared"]
        top, bottom, x = simulate(m, params, grid, record, PATHS, c, seed=int(H.timestamp()) % 2**31)
        idx = np.searchsorted(record, np.round(ends, 10))
        hit = np.where(bets.kind.to_numpy()[:, None] == "reach", top[idx] >= logs[:, None], bottom[idx] <= logs[:, None])
        out[m] = hit.mean(axis=1)
        # options re-priced from the very same paths
        errs = []
        for T, ks, iv in tgts:
            if T in expiries:
                j = int(np.searchsorted(record, round(T, 10)))
                st = np.exp(x[j] - c * T)
                st /= st.mean()
                errs += [implied_vol(np.maximum(st - np.exp(k), 0).mean(), 1.0, np.exp(k), T, "C") - v for k, v in zip(ks, iv)]
        report[f"{m}_fit_rmse"] = rmse
        report[f"{m}_mc_rmse"] = float(np.sqrt(np.nanmean(np.square(errs)))) if errs else np.nan
    prices = pd.DataFrame(out, index=bets.index)
    return prices, report


def _work(H):
    prices, report = price_hour(H, _smiles[H], _bets[_bets.H == H], _last)
    return prices, report


def load():
    d = pd.read_parquet(ROOT / "data" / "comparison.parquet")
    d = d[d.orders >= MIN_ORDERS].copy()
    c = pd.read_parquet(ROOT / "data" / "contracts.parquet").set_index("condition_id")
    d["end"] = d.condition_id.map(c.end)
    s = pd.read_parquet(ROOT / "data" / "surface.parquet")
    s = s[(s.status == "ok") & s.time.isin(d.H.unique())]
    smiles = {h: [Smile.from_row(r) for _, r in g.sort_values("T").iterrows()] for h, g in s.groupby("time")}
    return d[d.H.isin(smiles)], smiles


if __name__ == "__main__":
    d, smiles = load()
    hours = sorted(d.H.unique())
    if len(sys.argv) > 1:                                   # quick trial: python src/realistic.py 5
        hours = hours[:: max(1, len(hours) // int(sys.argv[1]))][: int(sys.argv[1])]
    suffix = "_trial" if len(sys.argv) > 1 else ""
    part = ROOT / "data" / f"realistic_parts{suffix}.pkl"           # progress, so a crash loses little
    prices, reports = pd.read_pickle(part) if part.exists() else ([], [])
    done = {r["time"] for r in reports}
    todo = [h for h in hours if h not in done]
    print(f"{len(d):,} bet-hours in {len(hours)} hours; {len(todo)} still to do", flush=True)
    workers = max(1, min(os.cpu_count(), 5))                       # each worker needs ~0.5 GB
    with Pool(workers, initializer=_start, initargs=(smiles, d)) as pool:
        for n, (p, r) in enumerate(pool.imap(_work, todo, chunksize=4), 1):
            prices.append(p)
            reports.append(r)
            if n % 50 == 0 or n == len(todo):
                pd.to_pickle((prices, reports), part)
                print(f"{n} of {len(todo)} hours", flush=True)
    out = d.join(pd.concat(prices))
    rep = pd.DataFrame(reports)
    out.to_parquet(ROOT / "data" / f"realistic{suffix}.parquet", index=False)
    rep.to_parquet(ROOT / "data" / f"calibration{suffix}.parquet", index=False)
    part.unlink()
    print(rep.filter(like="rmse").describe(percentiles=[.5, .9]).mul(100).round(2).to_string())
