import numpy as np
import pytest

from pricing import (above, call, implied_vol, put, touch_black_scholes, touch_lower, touch_reflection, touch_upper)

S, T, V = 100.0, 0.25, 0.6
STRIKES = np.arange(40, 251, 5.0)


def limits(B, spot=S, sigma=V):
    C, P = (lambda K: call(spot, K, T, sigma)), (lambda K: put(spot, K, T, sigma))
    return touch_lower(spot, B, STRIKES, C, P, lambda K: above(spot, K, T, lambda _: sigma)), touch_upper(spot, B, STRIKES, C, P)


# --- Ordinary options and digitals ---

def test_put_call_parity():
    assert call(S, 90, T, V) - put(S, 90, T, V) == pytest.approx(S - 90)

@pytest.mark.parametrize("K,kind", [(70, "P"), (100, "C"), (150, "C")])
def test_implied_vol_recovers_the_input(K, kind):
    price = (call if kind == "C" else put)(S, K, T, V)
    assert implied_vol(price, S, K, T, kind) == pytest.approx(V, abs=1e-6)

def test_impossible_price_gives_nan():
    assert np.isnan(implied_vol(5.0, S, 90, T, "C"))         # worth at least 10

def test_digital_matches_textbook_when_smile_is_flat():
    from scipy.stats import norm
    s = V * T ** 0.5
    assert above(S, 110, T, lambda K: V) == pytest.approx(norm.cdf(np.log(S / 110) / s - s / 2), abs=1e-6)

def test_falling_smile_makes_the_digital_worth_more():
    falling = lambda K: V - 0.2 * np.log(K / 110)            # same volatility AT 110, but sloping down
    assert above(S, 110, T, falling) > above(S, 110, T, lambda K: V) + 0.02


# --- Black-Scholes touch price ---

@pytest.mark.parametrize("B", [85, 120])
def test_touch_price_matches_simulation(B):
    rng, n, steps = np.random.default_rng(1), 20_000, 2_000
    x, hit, dt = np.zeros(n), np.zeros(n, bool), T / steps
    for _ in range(steps):
        x += -V**2 / 2 * dt + V * dt**0.5 * rng.standard_normal(n)
        hit |= (S * np.exp(x) >= B) if B > S else (S * np.exp(x) <= B)
    assert -0.02 < hit.mean() - touch_black_scholes(S, B, T, V) < 0.01      # checking in steps misses a few touches

def test_touching_is_likelier_than_finishing_beyond():
    assert touch_black_scholes(S, 120, T, V) > above(S, 120, T, lambda K: V)

def test_simple_formula_is_too_high_for_reach_and_too_low_for_dip():
    assert touch_reflection(S, 120, T, V) > touch_black_scholes(S, 120, T, V)
    assert touch_reflection(S, 85, T, V) < touch_black_scholes(S, 85, T, V)


# --- Model-free limits ---

@pytest.mark.parametrize("B", [60, 70, 85, 95, 105, 120, 150, 200])
def test_limits_are_ordered_and_contain_black_scholes(B):
    lo, hi = limits(B)
    assert 0 <= lo.value <= touch_black_scholes(S, B, T, V) <= hi.value <= 1

def wild_paths(n, steps, rng):
    """Deliberately NOT Black-Scholes: changing volatility, fat tails and sudden jumps."""
    vol = np.exp(rng.normal(-3.5, 0.7, (n, 1)) + 0.3 * np.cumsum(rng.normal(0, 0.2, (n, steps)), axis=1))
    jumps = (rng.random((n, steps)) < 0.01) * rng.normal(0, 0.15, (n, steps))
    return np.hstack([np.full((n, 1), S), S * np.exp(np.cumsum(vol * rng.standard_t(4, (n, steps)) + jumps, axis=1))])

def first_touch(paths, B):
    hits = paths >= B if B > S else paths <= B
    return hits.any(axis=1), paths[np.arange(len(paths)), hits.argmax(axis=1)]

@pytest.mark.parametrize("B,K", [(120, 90), (120, 115), (150, 100), (85, 100), (85, 90), (60, 95)])
def test_upper_hedge_covers_the_bet_on_every_path_even_with_jumps(B, K):
    p = wild_paths(5_000, 60, np.random.default_rng(B + K))
    hit, at = first_touch(p, B)
    end, n = p[:, -1], 1 / abs(B - K)
    option = np.maximum(end - K, 0) if B > S else np.maximum(K - end, 0)
    forward = np.where(hit, (at - end) if B > S else (end - at), 0)
    assert hit.any() and not hit.all()
    assert (n * (option + forward) >= hit - 1e-9).all()

@pytest.mark.parametrize("B,y", [(120, 70), (120, 100), (85, 130), (85, 105)])
def test_lower_hedge_never_pays_more_than_the_bet_without_jumps(B, y):
    p = wild_paths(5_000, 60, np.random.default_rng(B + y))
    hit, _ = first_touch(p, B)                               # assume we trade at exactly B
    end, n = p[:, -1], 1 / abs(B - y)
    if B > S:
        pay = (end >= B) + n * (np.maximum(end - B, 0) - np.maximum(y - end, 0) + hit * (B - end))
    else:
        pay = (end <= B) + n * (np.maximum(B - end, 0) - np.maximum(end - y, 0) + hit * (end - B))
    assert (pay <= hit + 1e-9).all()

def test_limits_hold_in_a_stochastic_volatility_market():
    """Price options and the bet in a completely different model. The limits must still hold."""
    rng, n, steps = np.random.default_rng(4), 60_000, 500
    x, v, dt = np.zeros(n), np.full(n, 0.36), T / 500
    top, bottom = np.zeros(n), np.zeros(n)
    for _ in range(steps):
        z = rng.standard_normal(n)
        w = -0.7 * z + 0.51**0.5 * rng.standard_normal(n)
        x += -v / 2 * dt + np.sqrt(v * dt) * z
        v = np.abs(v + 4 * (0.36 - v) * dt + 1.2 * np.sqrt(v * dt) * w)
        top, bottom = np.maximum(top, x), np.minimum(bottom, x)
    end = S * np.exp(x)
    end *= S / end.mean()
    C, P = (lambda K: np.maximum(end - K, 0).mean()), (lambda K: np.maximum(K - end, 0).mean())
    for B in (85, 120, 140):
        true = (S * np.exp(top) >= B).mean() if B > S else (S * np.exp(bottom) <= B).mean()
        lo = touch_lower(S, B, STRIKES, C, P, lambda K: (end >= K).mean()).value
        hi = touch_upper(S, B, STRIKES, C, P).value
        assert lo - 0.01 < true < hi + 0.01

def test_upper_limit_never_exceeds_one():
    assert limits(101)[1].value <= 1
