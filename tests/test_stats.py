import numpy as np
import pandas as pd

from stats import ENTRY_DELAY, block_days, bootstrap, daily_sums, forecasts, regression, trades, REGRESSORS

DAY0 = pd.Timestamp("2026-03-01", tz="UTC")


def test_block_days_are_runs_of_consecutive_days():
    idx = block_days(31, np.random.default_rng(1), block=7)
    assert len(idx) == 31
    steps = np.diff(idx)[np.arange(30) % 7 != 6]           # inside each block
    assert np.all((steps == 1) | (steps == -30))           # wraps round the month


def test_bootstrap_interval_covers_the_truth_and_widens_with_correlation():
    rng = np.random.default_rng(0)
    days = pd.date_range(DAY0, periods=60, freq="D")

    def width(shock_per_day):
        # 50 rows a day; each day shares one shock, as all bets share the Bitcoin path
        shock = rng.normal(0, shock_per_day, len(days))
        rows = pd.DataFrame({"day": np.repeat(days, 50)})
        rows["y"] = 1.0 + np.repeat(shock, 50) + rng.normal(0, 1, len(rows))
        rows["n"] = 1.0
        daily = daily_sums(rows, rows.day, ["n", "y"])
        t = bootstrap(daily, lambda s: {"mean": s.y / s.n}, repeats=500)
        return t.high["mean"] - t.low["mean"]
    independent = width(0.0)
    assert 0.05 < independent < 0.10                       # about 2 x 1.96 / sqrt(3000) = 0.072
    assert width(1.0) > 3 * independent                     # shared shocks: far less information


def test_regression_matches_least_squares():
    rng = np.random.default_rng(2)
    n = 400
    d = pd.DataFrame({"H": DAY0 + pd.to_timedelta(rng.integers(0, 30 * 24, n), unit="h"),
                      "tau": rng.uniform(0.001, 0.1, n), "level": rng.uniform(60e3, 90e3, n),
                      "spot": 70e3, "atm_vol": 0.5, "orders": rng.integers(3, 50, n)})
    d["band_low"] = rng.uniform(0, 0.5, n)
    d["band_high"] = d.band_low + 0.01
    d["market"] = rng.uniform(0, 1, n)
    from stats import design
    X = design(d).to_numpy()
    y = 100 * (d.market - (d.band_low + d.band_high) / 2).abs()
    want = np.linalg.lstsq(X, y, rcond=None)[0]
    got, _ = regression(d)
    assert np.allclose(got.estimate[REGRESSORS].to_numpy(), want)


def bet(prices, winner="Yes", window="week", end=DAY0 + pd.Timedelta("10D")):
    H = [DAY0 + pd.Timedelta(hours=h) for h in range(len(prices))]
    return pd.DataFrame({"condition_id": "a", "H": H, "end": end, "market": prices, "half_spread": 0.01,
                         "winner": winner, "window": window})


def test_trade_enters_one_hour_after_the_signal_and_pays_the_spread():
    d = bet([0.30, 0.40, 0.50])
    signal = pd.Series([1, 1, 0], d.index)                  # buy "Yes" at the first two hours
    t = trades(d, signal)
    assert len(t) == 1                                      # one trade per bet
    assert t.H[0] == d.H[0] + ENTRY_DELAY                   # not at the signal's own price
    assert np.isclose(t.cash[0], 0.40 + 0.01)
    assert np.isclose(t.pnl[0], 1 - 0.41)


def test_buying_no_when_too_high():
    d = bet([0.30, 0.40], winner="Yes")
    t = trades(d, pd.Series([-1, 0], d.index))
    assert np.isclose(t.cash[0], 0.60 + 0.01) and t.payoff[0] == 0


def test_no_trade_without_a_later_price():
    d = bet([0.30])
    assert len(trades(d, pd.Series([1], d.index))) == 0


def test_forecast_uses_the_last_price_before_the_horizon():
    end = DAY0 + pd.Timedelta("10D")
    d = bet([0.1, 0.2, 0.3], end=end)
    d["H"] = [end - pd.Timedelta("8D"), end - pd.Timedelta("6D"), end - pd.Timedelta("4D")]
    d["band_low"], d["band_high"] = 0.2, 0.3
    f = forecasts(d)
    assert len(f) == 1 and f.market.iloc[0] == 0.2           # 6 days before: last one at least 5 days out
    d["H"] = [end - pd.Timedelta("9D"), end - pd.Timedelta("8D"), end - pd.Timedelta("1D")]
    assert forecasts(d).empty                                # 8 days before is more than 1.5 x 5 days: stale


def test_pooled_frame_counts_shared_hours_once(tmp_path, monkeypatch):
    import stats
    a = pd.DataFrame({"condition_id": ["a", "a"], "H": [DAY0, DAY0 + pd.Timedelta("1h")], "market": [0.1, 0.2]})
    b = pd.DataFrame({"condition_id": ["a", "b"], "H": [DAY0 + pd.Timedelta("1h")] * 2, "market": [0.2, 0.3]})
    a.to_parquet(tmp_path / "2026-02.parquet")
    b.to_parquet(tmp_path / "2026-03.parquet")
    monkeypatch.setattr(stats, "judge", lambda d: d)
    monkeypatch.setattr(stats, "month_path", lambda m, suffix="": tmp_path / f"{m}{suffix}.parquet")
    d = stats.pooled_frame(["2026-02", "2026-03"])
    assert len(d) == 3 and d.index.is_unique
    assert list(d.month) == ["2026-02", "2026-02", "2026-03"]


def test_bet_titles_use_new_york_dates():
    from export_app_data import title
    r = pd.Series({"kind": "dip", "level": 67000.0, "window": "day", "end": pd.Timestamp("2026-03-27 04:00", tz="UTC")})
    assert title(r) == "Will Bitcoin dip to $67,000 on 26 Mar?"
    r = pd.Series({"kind": "reach", "level": 2e5, "window": "deadline", "end": pd.Timestamp("2026-01-01 05:00", tz="UTC")})
    assert title(r) == "Will Bitcoin reach $200,000 by 31 Dec 2025?"


def test_hit_rate_does_not_favour_bets_that_end_early():
    """A bet that pays out stops trading, so it has few hours; that must not give it more weight."""
    from export_web import hit_rate
    start = pd.Timestamp("2026-03-01", tz="UTC")
    rows = [dict(condition_id="short", H=start, market=0.5, winner="Yes")]
    rows += [dict(condition_id="long", H=start + pd.Timedelta(hours=h), market=0.5 + h / 1000, winner="No") for h in range(50)]
    rows += [dict(condition_id="open", H=start, market=0.9, winner=None)]
    price, happened, bets = hit_rate(pd.DataFrame(rows))
    assert (price, happened, bets) == (0.5, 0.5, 2)
