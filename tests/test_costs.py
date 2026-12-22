import numpy as np
import pandas as pd

from compare import FUNDING_RATE, OPTION_COST
from hedge_cost import FEE_CAP, FEE_RATE, bucket_table, relative_cost
from sensitivity import outside_share, parts


def bets(market, upper, lower, tau, spread):
    d = pd.DataFrame({"market": market, "upper": upper, "lower": lower, "tau": tau})
    locked = np.where(d.market > d.upper, 1 - d.market, d.market)
    d["cost"] = spread + OPTION_COST + FUNDING_RATE * d.tau * locked
    d["outside"] = d.market - np.clip(d.market, d.lower, d.upper)
    return d


def test_parts_recover_the_three_costs():
    d = bets([0.30, 0.05, 0.50], [0.20, 0.10, 0.90], [0.0, 0.08, 0.10], [0.5, 0.1, 1.0], 0.007)
    spread, carry = parts(d)
    assert np.allclose(spread, 0.007)
    assert np.allclose(carry, [0.5 * 0.70, 0.1 * 0.05, 1.0 * 0.50])


def test_share_outside_matches_the_papers_rule_at_the_papers_costs():
    d = bets([0.30, 0.215, 0.05, 0.50], [0.20, 0.20, 0.10, 0.90], [0.0, 0.0, 0.08, 0.10],
             [0.5, 0.01, 0.1, 1.0], 0.005)
    spread, carry = parts(d)
    assert outside_share(d, spread, carry, 1, OPTION_COST, FUNDING_RATE) == (np.abs(d.outside) > d.cost).mean()
    assert outside_share(d, spread, carry, 0, 0, 0) == (d.outside != 0).mean()


def test_option_fee_is_capped_at_an_eighth_of_the_price():
    trades = pd.DataFrame({"otm": [0.02, 0.02, 0.3, 0.3], "days": [10, 10, 10, 10],
                           "spread": [0.01, 0.03, 0.05, 0.05],
                           "fee": np.minimum(FEE_RATE / np.array([0.05, 0.05, 0.0005, 0.0005]), FEE_CAP)})
    t = bucket_table(trades)
    near = relative_cost(t, [0.02], [10])[0]
    far = relative_cost(t, [0.3], [10])[0]
    assert np.isclose(near, 0.02 + FEE_RATE / 0.05)
    assert np.isclose(far, 0.05 + FEE_CAP)


def test_unknown_bucket_falls_back_to_the_median_cost():
    trades = pd.DataFrame({"otm": [0.02, 0.3], "days": [10, 10], "spread": [0.0, 0.0], "fee": [0.01, 0.03]})
    t = bucket_table(trades)
    assert np.isclose(relative_cost(t, [0.02], [200])[0], t.cost.median())


def test_holm_adjustment_matches_a_hand_computed_case():
    from multiple_testing import holm
    assert np.allclose(holm(np.array([0.01, 0.04, 0.03])), [0.03, 0.06, 0.06])


def test_romano_wolf_with_one_rule_is_the_raw_bootstrap_p_value():
    from multiple_testing import romano_wolf
    rng = np.random.default_rng(1)
    t_boot = np.abs(rng.standard_normal((20000, 1)))
    adj = romano_wolf(np.array([1.96]), t_boot)
    assert np.isclose(adj[0], (t_boot[:, 0] >= 1.96).mean())
    assert abs(adj[0] - 0.05) < 0.01


def test_romano_wolf_is_never_below_the_single_test_p_value():
    from multiple_testing import romano_wolf
    rng = np.random.default_rng(2)
    t_boot = np.abs(rng.standard_normal((20000, 4)))
    t_obs = np.array([2.8, 1.0, 0.3, 2.0])
    adj = romano_wolf(t_obs, t_boot)
    single = [(t_boot[:, j] >= t_obs[j]).mean() for j in range(4)]
    assert np.all(adj >= np.array(single) - 1e-12)
    assert adj[0] <= adj[3] <= adj[1] <= adj[2]
