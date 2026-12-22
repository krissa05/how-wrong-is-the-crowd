import numpy as np
import pandas as pd
import pytest

from compare import Smile, decompose, hourly_market, price_touch
from pricing import touch_black_scholes

NOW = pd.Timestamp("2026-03-10 12:00", tz="UTC")
YEAR = 365 * 86400


def flat_smile(days, vol=0.6, spot=70000.0, carry=0.0):
    T = days / 365
    strikes = np.arange(40000, 120001, 1000.0)
    F = spot * np.exp(carry * T)
    return Smile(NOW + pd.Timedelta(days=days), T, F, spot, np.array([vol**2 * T, 0, 0, 0, 0.1]),
                 np.log(strikes.min() / F), np.log(strikes.max() / F), strikes)


@pytest.mark.parametrize("kind,B", [("reach", 78000.0), ("dip", 63000.0)])
def test_black_scholes_price_lies_inside_the_limits(kind, B):
    end = NOW + pd.Timedelta(days=7)
    smiles = [flat_smile(3), flat_smile(7), flat_smile(14)]
    p = price_touch(kind, 70000.0, B, 7 / 365, end, smiles)
    assert 0 < p["lower"] <= p["full"] <= p["upper"] < 1
    assert p["full"] == pytest.approx(touch_black_scholes(70000.0, B, 7 / 365, 0.6))
    assert p["lower_expiry"] == smiles[1].expiry and p["upper_expiry"] == smiles[1].expiry

def test_no_option_after_the_bet_means_no_upper_limit():
    p = price_touch("reach", 70000.0, 78000.0, 30 / 365, NOW + pd.Timedelta(days=30), [flat_smile(7)])
    assert p["upper"] == 1.0 and p["lower"] > 0

def test_funding_cost_moves_the_barrier_the_safe_way():
    """With the forward above spot, using the unshifted barrier would overstate the lower limit
    for reach bets and understate the upper limit for dip bets."""
    from pricing import touch_lower, touch_upper
    end, S = NOW + pd.Timedelta(days=30), 70000.0
    sm = flat_smile(30, carry=0.08)
    reach = price_touch("reach", S, 80000.0, 30 / 365, end, [sm])
    dip = price_touch("dip", S, 60000.0, 30 / 365, end, [sm])
    assert reach["lower"] < touch_lower(S, 80000.0, sm.strikes, sm.C, sm.P, sm.above).value
    assert dip["upper"] > touch_upper(S, 60000.0, sm.strikes, sm.C, sm.P).value

def test_decomposition_adds_up_and_respects_costs():
    d = decompose(np.array([0.50, 0.70, 0.20, 0.33]), np.array([0.40, 0.40, 0.40, 0.40]),
                  np.array([0.30, 0.30, 0.30, 0.30]), np.array([0.60, 0.60, 0.60, 0.60]), 0.02)
    assert np.allclose(d.reported, d.real + d.model)
    assert list(d.real.round(4)) == [0, 0.08, -0.08, 0]                 # inside, 10 above, 10 below, inside
    assert list(d.outside.round(4)) == [0, 0.10, -0.10, 0]

def test_market_price_uses_only_the_previous_hour():
    t = pd.to_datetime(["2026-03-10 10:05", "2026-03-10 10:50", "2026-03-10 11:00", "2026-03-10 11:30"], utc=True)
    o = pd.DataFrame(dict(condition_id="x", time=t, D=[1, -1, 1, 1], price=[0.40, 0.36, 0.90, 0.92]))
    m = hourly_market(o).set_index("H")
    assert m.market[pd.Timestamp("2026-03-10 11:00", tz="UTC")] == pytest.approx(0.38)
    assert m.half_spread[pd.Timestamp("2026-03-10 11:00", tz="UTC")] == pytest.approx(0.02)
    assert m.market[pd.Timestamp("2026-03-10 12:00", tz="UTC")] == pytest.approx(0.91)

def test_last_ten_orders_only():
    t = pd.date_range("2026-03-10 10:00", periods=15, freq="2min", tz="UTC")
    o = pd.DataFrame(dict(condition_id="x", time=t, D=1, price=[0.1] * 5 + [0.5] * 10))
    assert hourly_market(o).market.iloc[0] == pytest.approx(0.5)


def test_cost_follows_the_direction_of_the_trade():
    from report_models import directional_cost
    from compare import FUNDING_RATE, OPTION_COST
    d = pd.DataFrame(dict(market=[0.02, 0.02], upper=[1.0, 1.0], tau=[1.0, 1.0]))
    d["cost"] = 0.001 + OPTION_COST + FUNDING_RATE * d.market            # step 5: market below its upper limit
    above = directional_cost(d, pd.Series([0.0, 0.0]))                   # market above a model price of 0
    below = directional_cost(d, pd.Series([0.5, 0.5]))
    assert above.iloc[0] == pytest.approx(0.001 + OPTION_COST + FUNDING_RATE * 0.98)
    assert below.iloc[0] == pytest.approx(0.001 + OPTION_COST + FUNDING_RATE * 0.02)


@pytest.mark.parametrize("kind,B", [("reach", 78000.0), ("dip", 63000.0)])
def test_jump_proof_lower_limit_is_the_best_digital_and_below_the_no_jump_limit(kind, B):
    from jump_bound import jump_lower
    end = NOW + pd.Timedelta(days=7)
    smiles = [flat_smile(3), flat_smile(7), flat_smile(14)]
    p = price_touch(kind, 70000.0, B, 7 / 365, end, smiles)
    j = jump_lower(kind, 70000.0, B, end, smiles)
    digital = smiles[1].above(B) if kind == "reach" else 1 - smiles[1].above(B)
    assert j == pytest.approx(digital)            # the latest expiry before the end is the dearest digital here
    assert 0 < j < p["lower"]                     # dropping the no-jump assumption loosens the limit
