"""Step 4: fit an arbitrage-checked volatility surface for every hour.

    python src/surface.py          builds data/surface.parquet (takes several minutes)

For each hour and each option expiry we take the latest trade on every out-of-the-money
option, and fit one SVI curve. Only trades made before that hour are used.
"""
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.optimize import least_squares
from scipy.special import ndtr

from period import FIRST, NEXT, data, daily_files, deribit_days

ROOT = Path(__file__).resolve().parents[1]
YEAR = 365 * 86_400
LOOKBACK = pd.Timedelta("12h")
MIN_DAYS, MIN_OPTIONS, MAX_RMSE = 1.0, 7, 0.05
PARAMS = ["a", "b", "rho", "m", "s"]


# --- The SVI curve ----------------------------------------------------------

def svi(p, k):
    """Total variance (volatility squared x time) at k = ln(strike / forward)."""
    a, b, rho, m, s = p
    return a + b * (rho * (k - m) + np.sqrt((k - m) ** 2 + s ** 2))


def butterfly(p, k):
    """Must be >= 0 everywhere, otherwise the curve implies negative probabilities."""
    a, b, rho, m, s = p
    r = np.sqrt((k - m) ** 2 + s ** 2)
    w = np.maximum(svi(p, k), 1e-9)
    w1, w2 = b * (rho + (k - m) / r), b * s ** 2 / r ** 3
    return (1 - k * w1 / (2 * w)) ** 2 - w1 ** 2 / 4 * (1 / w + 0.25) + w2 / 2


def fit_slice(k, iv, T, previous=None):
    """Fit one expiry. `previous` is (params, k_min, k_max) of the next-shorter expiry."""
    k, iv = np.asarray(k, float), np.asarray(iv, float)
    grid = np.linspace(k.min() - 0.02, k.max() + 0.02, 60)
    shared = np.array([])
    if previous is not None:
        lo, hi = max(previous[1], k.min()), min(previous[2], k.max())
        shared = np.linspace(lo, hi, 30) if hi > lo else shared
        floor = svi(previous[0], shared)
    near = iv[np.argmin(abs(k))]
    vega = np.exp(-0.5 * (k / (near * np.sqrt(T))) ** 2)
    weight = np.sqrt(np.maximum(vega, 0.05))             # trust near-the-money options more

    def residuals(p):
        w = svi(p, k)
        out = [weight * (np.sqrt(np.maximum(w, 1e-9) / T) - iv) / 0.02,
               500 * np.minimum(butterfly(p, grid), 0),                    # no negative probabilities
               1e3 * np.minimum(svi(p, grid), 0)]
        if shared.size:
            out.append(50 * np.minimum((svi(p, shared) - floor) / (near ** 2 * T), 0))   # no calendar arbitrage
        return np.concatenate(out)

    w0 = near ** 2 * T
    spread = max(near * np.sqrt(T), 0.02)
    lo = [-2 * w0, 1e-6, -0.99, -2 * spread - 0.1, 0.005]
    hi = [4 * w0, 2.0, 0.99, 2 * spread + 0.1, 2.0]
    best = None
    for rho, s in ((-0.2, spread), (0.2, spread / 2), (-0.5, 2 * spread)):
        x0 = np.clip([w0 / 2, w0 / (2 * s), rho, 0.0, s], lo, hi)
        x0 = np.minimum(np.maximum(x0, np.array(lo) + 1e-9), np.array(hi) - 1e-9)
        r = least_squares(residuals, x0, bounds=(lo, hi), x_scale=np.maximum(abs(x0), 1e-3), max_nfev=200)
        if best is None or r.cost < best.cost:
            best = r
    p = best.x
    rmse = float(np.sqrt(np.mean((np.sqrt(np.maximum(svi(p, k), 1e-9) / T) - iv) ** 2)))
    return p, rmse, float(butterfly(p, grid).min())


# --- Option trades ----------------------------------------------------------

def recover_log_moneyness(price, iv, T, is_call):
    """Find ln(strike / forward) from a trade.

    Deribit quotes the option price in bitcoin, i.e. divided by the forward. Given the
    volatility, that ratio depends only on strike / forward, so we can solve for it.
    """
    s = iv * np.sqrt(T)
    lo, hi = np.full(len(s), -3.0), np.full(len(s), 3.0)
    sign = np.where(is_call, 1.0, -1.0)
    for _ in range(60):                                   # bisection on all trades at once
        k = (lo + hi) / 2
        d1 = -k / s + s / 2
        value = sign * (ndtr(sign * d1) - np.exp(k) * ndtr(sign * (d1 - s)))
        too_high = np.where(is_call, value > price, value < price)
        lo, hi = np.where(too_high, k, lo), np.where(too_high, hi, k)
    return (lo + hi) / 2


def prepare(t):
    """Clean Deribit trades and add expiry, strike and the forward each one implies."""
    t = t[t.iv.between(5, 400) & t.block_trade_id.isna() & t.combo_id.isna()].copy()   # drop negotiated trades
    parts = t.instrument_name.str.split("-", expand=True)
    t["expiry"] = (pd.to_datetime(parts[1], format="%d%b%y", utc=True) + pd.Timedelta(hours=8)).astype("datetime64[ms, UTC]")
    t["strike"], t["is_call"] = parts[2].astype(float), parts[3] == "C"
    t["time"] = pd.to_datetime(t.timestamp, unit="ms", utc=True).astype("datetime64[ms, UTC]")
    t["iv"] = t.iv / 100
    t["T"] = (t.expiry - t.time).dt.total_seconds() / YEAR
    t = t[t["T"] > 0].copy()
    k = recover_log_moneyness(t.price.values, t.iv.values, t["T"].values, t.is_call.values)
    basis = -k + np.log(t.strike / t.index_price)         # ln(forward / spot)
    near = abs(np.log(t.strike / t.index_price)) < 0.15   # only reliable near the money
    t["basis"] = basis.where(near & (abs(basis) < 0.2))
    keep = ["time", "instrument_name", "expiry", "strike", "is_call", "iv", "index_price", "basis"]
    return t[keep].sort_values("time", kind="stable").reset_index(drop=True)


def load_trades():
    files = [f for f in daily_files("deribit", deribit_days()) if f.exists()]
    if not files:
        sys.exit("No data found. Run: python src/download_data.py deribit")
    return prepare(pd.concat([read_day(f) for f in files], ignore_index=True))


def read_day(f):
    """One day of option trades. A day with no block or combo trades has no column for them."""
    cols = ["timestamp", "price", "iv", "instrument_name", "index_price", "block_trade_id", "combo_id"]
    have = pq.read_schema(f).names
    day = pd.read_parquet(f, columns=[c for c in cols if c in have])
    return day.reindex(columns=cols)


# --- One hour's surface -----------------------------------------------------

def snapshot(trades, now):
    """Fit every expiry at time `now`, shortest first. Returns one row per expiry."""
    times = trades.time.values
    i, j = np.searchsorted(times, [np.datetime64((now - LOOKBACK).tz_localize(None), "ms"),
                                   np.datetime64(now.tz_localize(None), "ms")])
    recent = trades.iloc[i:j]                             # strictly before `now`: no looking ahead
    if recent.empty:
        return []
    spot, rows, previous = float(recent.index_price.iloc[-1]), [], None
    for expiry, g in recent.groupby("expiry"):
        T = (expiry - now).total_seconds() / YEAR
        if T * 365 < MIN_DAYS:
            continue
        basis = g.basis.median() if g.basis.notna().sum() >= 5 else 0.0
        k = np.log(g.strike / g.index_price) - basis      # measured when each trade happened
        otm = np.where(g.is_call, k >= 0, k < 0)
        g = g.assign(k=k)[otm].groupby("instrument_name").tail(1)
        row = dict(time=now, expiry=expiry, T=T, spot=spot, forward=spot * np.exp(basis), options=len(g))
        if len(g) < MIN_OPTIONS:
            rows.append({**row, "status": "too few options"})
            continue
        p, rmse, worst = fit_slice(g.k, g.iv, T, previous)
        status = "ok" if rmse <= MAX_RMSE else "poor fit"
        if status == "ok" and worst < -1e-3:
            status = "butterfly arbitrage"
        calendar = 0.0
        if status == "ok" and previous is not None:
            lo, hi = max(previous[1], g.k.min()), min(previous[2], g.k.max())
            if hi > lo:
                x = np.linspace(lo, hi, 100)
                calendar = float(((svi(p, x) - svi(previous[0], x)) / svi(previous[0], x)).min())
                if calendar < -0.01:
                    status = "calendar arbitrage"
        rows.append({**row, **dict(zip(PARAMS, p)), "k_min": g.k.min(), "k_max": g.k.max(), "rmse": rmse,
                     "butterfly": worst, "calendar": calendar, "status": status, "strikes": sorted(g.strike.unique())})
        if status == "ok":
            previous = (p, g.k.min(), g.k.max())
    return rows


_trades = None


def _start():
    global _trades
    _trades = load_trades()


def _work(now):
    return snapshot(_trades, now)


if __name__ == "__main__":
    hours = list(pd.date_range(str(FIRST), f"{NEXT} 03:00", freq="h", tz="UTC"))
    rows = []
    with Pool(initializer=_start) as pool:
        for n, r in enumerate(pool.imap(_work, hours, chunksize=4), 1):
            rows += r
            if n % 100 == 0 or n == len(hours):
                print(f"{n} of {len(hours)} hours", flush=True)
    out = pd.DataFrame(rows)
    out.to_parquet(data("surface"), index=False)
    print("\n" + out.status.value_counts().to_string())
    good = out[out.status == "ok"]
    print(f"\nfit error in volatility points: median {good.rmse.median() * 100:.2f}, 90th percentile {good.rmse.quantile(.9) * 100:.2f}")
