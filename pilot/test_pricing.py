import numpy as np
from pricing import *
F, T = 100.0, 0.25
def test_parity():
    assert abs(black(F, 90, T, .6, "C") - black(F, 90, T, .6, "P") - 10) < 1e-9
def test_iv_roundtrip():
    assert abs(implied_vol(black(F, 120, T, .7), F, 120, T) - .7) < 1e-8
def test_digital_flat_smile_is_Nd2():
    s = .6 * T ** .5; d2 = np.log(F / 110) / s - s / 2
    assert abs(digital_above(F, 110, T, lambda K: .6) - norm.cdf(d2)) < 1e-5
def test_digital_is_tight_call_spread_with_skew():
    vf = lambda K: .6 - .2 * np.log(K / F)
    spread = (black(F, 109.9, T, vf(109.9)) - black(F, 110.1, T, vf(110.1))) / .2
    assert abs(digital_above(F, 110, T, vf) - spread) < 1e-4
def test_one_touch_vs_monte_carlo():
    rng = np.random.default_rng(1); n, N, sig = 20000, 1500, .6
    hits = {120: np.zeros(n, bool), 85: np.zeros(n, bool)}; x = np.zeros(n); dt = T / N
    for _ in range(N):
        x += -.5 * sig**2 * dt + sig * dt**.5 * rng.standard_normal(n); S = F * np.exp(x)
        hits[120] |= S >= 120; hits[85] |= S <= 85
    for B, h in hits.items():                    # discrete monitoring biases MC slightly LOW
        assert -.012 < h.mean() - one_touch_gbm(F, B, T, sig) < .008
def test_bounds_contain_model_price():
    Ks = np.arange(50, 201, 5.); c = lambda K: black(F, K, T, .6); p = lambda K: black(F, K, T, .6, "P")
    for B in (110, 120, 150, 85, 70):
        lo = touch_lower(B, F, Ks, c, p, lambda K: digital_above(F, K, T, lambda _: .6))
        assert lo <= one_touch_gbm(F, B, T, .6) <= touch_upper(B, F, Ks, c, p)
def test_svi_recovers_smile():
    k = np.linspace(-.4, .4, 15); w = svi_w([.02, .1, -.3, .02, .15], k)
    q = fit_svi(k, np.sqrt(w / T), T); assert np.max(abs(svi_w(q, k) - w)) < 1e-3
