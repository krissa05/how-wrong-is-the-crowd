import numpy as np
import pandas as pd
import pytest
from scipy.special import ndtr

from surface import butterfly, fit_slice, prepare, read_day, recover_log_moneyness, snapshot, svi

K = np.linspace(-0.4, 0.4, 25)
GOOD = np.array([0.01, 0.08, -0.3, 0.02, 0.15])
VOGT = np.array([-0.0410, 0.1331, 0.3060, 0.3586, 0.4153])      # the standard example of a curve WITH arbitrage


def test_fit_recovers_a_known_smile():
    T = 0.1
    p, rmse, worst = fit_slice(K, np.sqrt(svi(GOOD, K) / T), T)
    assert rmse < 0.002 and worst >= 0
    assert np.max(abs(svi(p, K) - svi(GOOD, K))) < 1e-3

def test_butterfly_check_catches_the_known_bad_curve():
    assert butterfly(VOGT, np.linspace(-1.5, 1.5, 300)).min() < 0
    assert butterfly(GOOD, np.linspace(-1.5, 1.5, 300)).min() > 0

def test_butterfly_formula_matches_prices():
    """The check is proportional to the probability density, which we can also get from option prices."""
    x = np.array([-0.3, 0.0, 0.25])
    def price(strike):
        s = np.sqrt(svi(GOOD, np.log(strike)))
        d1 = -np.log(strike) / s + s / 2
        return ndtr(d1) - strike * ndtr(d1 - s)
    st, h = np.exp(x), 1e-4
    density = (price(st + h) - 2 * price(st) + price(st - h)) / h ** 2
    w = svi(GOOD, x)
    d2 = -x / np.sqrt(w) - np.sqrt(w) / 2
    expected = butterfly(GOOD, x) / np.sqrt(2 * np.pi * w) * np.exp(-d2 ** 2 / 2) / st
    assert density == pytest.approx(expected, rel=1e-3)

def test_fitting_the_bad_curve_gives_a_clean_one():
    k = np.linspace(-1.5, 1.5, 60)
    assert fit_slice(k, np.sqrt(svi(VOGT, k)), 1.0)[2] > -1e-3

def test_calendar_rule_lifts_a_later_expiry_that_is_too_low():
    early, T = GOOD, 0.1
    data = np.sqrt(svi(early, K) * 0.9 / T)                      # total variance below the earlier expiry
    p, _, _ = fit_slice(K, data, T, previous=(early, K.min(), K.max()))
    assert ((svi(p, K) - svi(early, K)) / svi(early, K)).min() > -0.01

def test_recovers_the_forward():
    strike, fwd, iv, T = np.array([65000., 72000., 80000.]), 71000.0, np.array([.6, .5, .55]), np.full(3, 0.1)
    k, s = np.log(strike / fwd), iv * np.sqrt(T)
    d1 = -k / s + s / 2
    is_call = np.array([False, True, True])
    c = ndtr(d1) - np.exp(k) * ndtr(d1 - s)
    coin = np.where(is_call, c, c - 1 + np.exp(k))
    assert recover_log_moneyness(coin, iv, T, is_call) == pytest.approx(k, abs=1e-8)

def make_trades(n=400, seed=0):
    rng, now = np.random.default_rng(seed), pd.Timestamp("2026-03-10 12:00", tz="UTC")
    strike = rng.choice(np.arange(55000, 90001, 1000), n)
    is_call = strike >= 70000
    expiry, when = pd.Timestamp("2026-03-27 08:00", tz="UTC"), now - pd.to_timedelta(rng.uniform(0, 11, n), unit="h")
    T = np.asarray((expiry - when).total_seconds()) / (365 * 86400)
    k = np.log(strike / 70000)
    iv = 0.5 - 0.2 * k + k ** 2
    s = iv * np.sqrt(T)
    d1 = -k / s + s / 2
    c = ndtr(d1) - np.exp(k) * ndtr(d1 - s)
    raw = pd.DataFrame(dict(timestamp=[int(w.timestamp() * 1000) for w in when], iv=iv * 100, index_price=70000.0,
                            price=np.where(is_call, c, c - 1 + np.exp(k)), block_trade_id=None, combo_id=None,
                            instrument_name=[f"BTC-27MAR26-{x}-{'C' if q else 'P'}" for x, q in zip(strike, is_call)]))
    return raw, now

def test_snapshot_fits_synthetic_market():
    raw, now = make_trades()
    (row,) = snapshot(prepare(raw), now)
    assert row["status"] == "ok" and row["rmse"] < 0.005
    assert row["forward"] == pytest.approx(70000, rel=1e-3)

def test_snapshot_never_looks_ahead():
    raw, now = make_trades()
    future = raw.copy()
    future["timestamp"] += 12 * 3600 * 1000                     # all at or after `now`
    future = future[future.timestamp >= now.timestamp() * 1000].assign(iv=200.0)
    a, b = snapshot(prepare(raw), now), snapshot(prepare(pd.concat([raw, future])), now)
    assert len(future) > 100 and a[0]["a"] == b[0]["a"] and a[0]["options"] == b[0]["options"]

def test_negotiated_trades_are_ignored():
    raw, _ = make_trades()
    raw.loc[:99, "block_trade_id"] = "X"
    assert len(prepare(raw)) == len(raw) - 100


def test_a_day_without_block_trades_still_loads(tmp_path):
    day = pd.DataFrame({"timestamp": [1], "price": [0.1], "iv": [50.0], "instrument_name": ["ETH-26DEC25-3000-C"],
                        "index_price": [2900.0], "combo_id": [None], "amount": [1.0]})
    day.to_parquet(tmp_path / "d.parquet")
    got = read_day(tmp_path / "d.parquet")
    assert list(got.columns) == ["timestamp", "price", "iv", "instrument_name", "index_price", "block_trade_id", "combo_id"]
    assert got.block_trade_id.isna().all()
