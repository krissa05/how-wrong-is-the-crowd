"""Six trading rules were tested (three signals on two coins). Is the one positive result more than luck?

Every rule's trades are summed by calendar day, all six on one shared calendar, and the same 7-day blocks
are drawn for all of them in each bootstrap repeat, so the dependence between rules is kept. Each rule
gets a two-sided bootstrap p-value for "mean profit per trade is zero", then two corrections:
  - Holm: valid under any dependence, but conservative;
  - Romano and Wolf (2005) step-down: uses the joint bootstrap distribution of the largest
    studentised statistic, so it controls the family-wise error rate without assuming independence.
The samples match the paper's main trading table: Bitcoin holdout months and all Ethereum months.

    python src/multiple_testing.py
"""
import numpy as np
import pandas as pd

from period import DESIGN
from stats import BLOCK_DAYS, ROOT, block_days, daily_sums, months_ready, pooled_frame, signals, trades

REPEATS = 10_000


def rule_trades():
    out = {}
    for coin, suffix in (("Bitcoin", ""), ("Ethereum", "_eth")):
        d = pooled_frame(months_ready(suffix), suffix)
        if coin == "Bitcoin":
            d = d[d.month != DESIGN]
        for name, signal in signals(d).items():
            out[(coin, name)] = trades(d, signal)
    return out


def daily_panel(tr):
    """Two arrays (days x rules): profit in cents and number of trades, on one calendar."""
    first = min(t.H.min() for t in tr.values()).floor("D")
    last = max(t.H.max() for t in tr.values()).floor("D")
    days = pd.date_range(first, last, freq="D")
    pnl, n = [], []
    for t in tr.values():
        x = daily_sums(pd.DataFrame({"pnl": 100 * t.pnl, "n": 1.0}), t.H.dt.floor("D"), ["pnl", "n"])
        x = x.reindex(days, fill_value=0)
        pnl.append(x.pnl.to_numpy())
        n.append(x.n.to_numpy())
    return np.column_stack(pnl), np.column_stack(n)


def romano_wolf(t_obs, t_boot):
    """Step-down adjusted p-values. t_obs: (k,), t_boot: (repeats, k) of centred, studentised statistics."""
    order = np.argsort(-t_obs)
    adj = np.empty(len(t_obs))
    running = 0.0
    for step, j in enumerate(order):
        rest = order[step:]
        p = (np.max(t_boot[:, rest], axis=1) >= t_obs[j]).mean()
        running = max(running, p)
        adj[j] = running
    return adj


def holm(p):
    order = np.argsort(p)
    k = len(p)
    adj = np.empty(k)
    running = 0.0
    for step, j in enumerate(order):
        running = max(running, min(1.0, (k - step) * p[j]))
        adj[j] = running
    return adj


def main(seed=0):
    tr = rule_trades()
    pnl, n = daily_panel(tr)
    mean = pnl.sum(0) / n.sum(0)
    rng = np.random.default_rng(seed)
    draws = np.empty((REPEATS, pnl.shape[1]))
    for i in range(REPEATS):
        idx = block_days(len(pnl), rng, BLOCK_DAYS)
        draws[i] = pnl[idx].sum(0) / np.maximum(n[idx].sum(0), 1)
    se = draws.std(0, ddof=1)
    raw = np.minimum(1.0, 2 * np.minimum((draws <= 0).mean(0), (draws >= 0).mean(0)))
    t_obs = np.abs(mean) / se
    t_boot = np.abs(draws - mean) / se
    out = pd.DataFrame({
        "coin": [k[0] for k in tr], "rule": [k[1] for k in tr],
        "trades": [len(t) for t in tr.values()],
        "cents_per_trade": mean,
        "low": np.quantile(draws, 0.025, axis=0), "high": np.quantile(draws, 0.975, axis=0),
        "p_raw": raw, "p_holm": holm(raw), "p_romano_wolf": romano_wolf(t_obs, t_boot)})
    out.to_csv(ROOT / "results" / "multiple_testing.csv", index=False, float_format="%.4f")
    print(out.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    best = out.loc[out.cents_per_trade.idxmax()]
    print(f"\nBest rule: {best.coin}, '{best.rule}': {best.cents_per_trade:.1f} cents per trade, "
          f"raw p = {best.p_raw:.3f}, Holm p = {best.p_holm:.3f}, Romano-Wolf p = {best.p_romano_wolf:.3f}")


if __name__ == "__main__":
    main()
