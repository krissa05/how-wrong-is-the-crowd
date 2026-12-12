import math

import numpy as np
import pandas as pd
import pytest

from compare import Smile
from models import (LocalVol, as_dict, cf_bates, cf_heston, cf_of, cf_term, fit, fourier_calls, mc_ivs, model_ivs, targets,
                    touch_probability)
from pricing import call, touch_black_scholes

K = np.array([-0.3, -0.1, 0.0, 0.1, 0.3])
TRUE = [0.3, 4.0, 0.5, 1.5, -0.4]                     # v0, kappa, theta, xi, rho


def smile(T, params, kmin=-0.6, kmax=0.6):
    return Smile(pd.Timestamp("2026-03-10", tz="UTC") + pd.Timedelta(days=365 * T), T, 1.0, 1.0,
                 np.array(params, float), kmin, kmax, np.exp(np.linspace(kmin, kmax, 25)))

def flat(T, vol=0.6):
    return smile(T, [vol ** 2 * T, 0, 0, 0, 0.1])


@pytest.mark.parametrize("T", [1 / 365, 0.1, 1.0])
def test_heston_without_vol_of_vol_is_black_scholes(T):
    cf = lambda u, t: cf_heston(u, t, 0.36, 2.0, 0.36, 0.02, 0.0)
    assert np.allclose(fourier_calls(cf, K, T, 0.6 * T ** 0.5), call(1.0, np.exp(K), T, 0.6), atol=1e-4)

def test_prices_are_martingales():
    for cf in (lambda u: cf_heston(u, 0.5, *TRUE), lambda u: cf_bates(u, 0.5, *TRUE, 3.0, -0.1, 0.15)):
        assert abs(cf(-1j) - 1) < 1e-12

def test_bates_matches_merton_series_when_volatility_is_fixed():
    lam, mu, delta, s, T = 2.0, -0.1, 0.15, 0.5, 0.25
    cf = lambda u, t: cf_bates(u, t, s * s, 1.0, s * s, 0.02, 0.0, lam, mu, delta)
    m = math.exp(mu + delta ** 2 / 2) - 1
    series = sum(math.exp(-lam * T) * (lam * T) ** j / math.factorial(j)
                 * call(math.exp(j * (mu + delta ** 2 / 2) - lam * m * T), np.exp(K), T,
                        math.sqrt(s * s + j * delta ** 2 / T)) for j in range(40))
    assert np.allclose(fourier_calls(cf, K, T, s * T ** 0.5), series, atol=1e-4)

def test_fit_recovers_heston_from_its_own_smiles():
    Ts = [3 / 365, 14 / 365, 45 / 365, 0.5]
    tg = []
    for T in Ts:
        ks = np.linspace(-0.25, 0.25, 7) * max(T, 0.05) ** 0.5
        tg.append((T, ks, model_ivs(lambda u, t: cf_heston(u, t, *TRUE), [(T, ks, np.full(7, 0.6))])[0]))
    p, rmse = fit("heston", tg)
    assert rmse < 0.003
    assert abs(p["rho"] - TRUE[4]) < 0.1 and abs(p["v0"] - TRUE[0]) < 0.03

def test_term_structure_model_with_one_variance_is_plain_heston():
    u = np.linspace(0.1, 50, 20) - 0.5j
    knots, thetas = np.array([0.05, 0.2, 0.6]), np.full(3, TRUE[2])
    a = cf_term(u, 0.4, TRUE[0], TRUE[1], TRUE[3], TRUE[4], knots, thetas)
    assert np.allclose(a, cf_heston(u, 0.4, *TRUE))
    b = cf_term(u, 0.4, TRUE[0], TRUE[1], TRUE[3], TRUE[4], knots, thetas, 3.0, -0.1, 0.15)
    assert np.allclose(b, cf_bates(u, 0.4, *TRUE, 3.0, -0.1, 0.15))

def test_term_structure_fits_a_bumpy_term_structure():
    """Smiles from a Heston whose variance level jumps between expiries: the term-structure fit
    recovers them, and the error a constant-parameter model leaves is what it fixes."""
    knots = np.array([2, 7, 14, 30, 90]) / 365
    truth = dict(v0=0.25, kappa=6.0, xi=2.0, rho=-0.3, knots=knots, thetas=np.array([0.2, 0.7, 0.25, 0.45, 0.3]),
                 lam=0.0, mu=0.0, delta=0.01)
    tg = []
    for T in knots:
        ks = np.linspace(-1.5, 1.5, 5) * 0.55 * T ** 0.5
        tg.append((T, ks, model_ivs(cf_of(truth), [(T, ks, np.full(5, 0.55))])[0]))
    _, rmse = fit("heston", tg)
    assert rmse < 0.003
def test_every_requested_time_is_recorded():
    from models import simulate, time_grid
    ends = [7 / 365, 60 / 365]
    top, _, _ = simulate("heston", TRUE, time_grid(max(ends), ends), ends, n=1000)
    assert (top[1] >= top[0]).all() and (top[1] > 0).all()

def test_local_vol_of_a_flat_surface_is_flat():
    lv = LocalVol([flat(0.02), flat(0.1), flat(0.5)])
    for t in (0.01, 0.05, 0.3, 0.8):
        assert np.allclose(lv.variance(t)[150:250], 0.36, rtol=1e-6)

def test_touch_by_simulation_matches_formula_even_with_daily_steps():
    lv = LocalVol([flat(0.02), flat(0.5)])
    b = np.log([1.1, 0.9, 1.2])
    got = touch_probability("localvol", lv, ["reach", "dip", "reach"], b, [7 / 365, 30 / 365, 60 / 365], n=40000)
    want = [touch_black_scholes(1, np.exp(x), T, 0.6) for x, T in zip(b, [7 / 365, 30 / 365, 60 / 365])]
    assert np.allclose(got, want, atol=0.01)

def test_local_vol_simulation_reproduces_a_skewed_surface():
    sm = [smile(T, [0.5 * 0.36 * T, 0.6 * 0.36 * T ** 0.5 * 0.5, -0.4, 0.0, 0.3 * T ** 0.5]) for T in (0.02, 0.1, 0.3)]
    tg = targets(sm)
    got = mc_ivs("localvol", LocalVol(sm), tg, n=60000)
    err = np.concatenate([g - iv for g, (_, _, iv) in zip(got, tg)])
    assert np.sqrt(np.nanmean(err ** 2)) < 0.01                 # within 1 volatility point

STEPPED = dict(v0=0.3, kappa=4.0, xi=1.5, rho=-0.4, knots=np.array([10 / 365, 0.1, 0.3]),
               thetas=np.array([0.2, 0.6, 0.35]), lam=0.0, mu=0.0, delta=0.01)

@pytest.mark.parametrize("kind,params", [("heston", TRUE), ("bates", TRUE + [3.0, -0.1, 0.15]), ("heston", STEPPED),
                                         ("bates", {**STEPPED, "lam": 3.0, "mu": -0.1, "delta": 0.15})])
def test_simulation_agrees_with_fourier_prices(kind, params):
    tg = [(T, np.array([-0.15, 0.0, 0.15]), np.full(3, 0.6)) for T in (14 / 365, 0.25)]
    exact = model_ivs(cf_of(as_dict(kind, params)), tg)
    got = mc_ivs(kind, params, tg, n=80000)
    assert np.allclose(np.concatenate(got), np.concatenate(exact), atol=0.01)
