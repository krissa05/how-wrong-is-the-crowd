"""The paper's key numbers must match the saved results, so the two can never drift apart.

Each check formats a number from results/ the way the paper prints it and looks for that text in
paper/paper.tex. If a result is rerun and changes, this test fails until the paper is updated.
"""
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
PAPER = (ROOT / "paper" / "paper.tex").read_text(encoding="utf8")


def stat(name, section, number, col="estimate"):
    t = pd.read_csv(ROOT / "results" / f"{name}.csv")
    return float(t[(t.section == section) & (t.number == number)][col].iloc[0])


def row(name, label, col="estimate"):
    return float(pd.read_csv(ROOT / "results" / f"{name}.csv", index_col=0).loc[label, col])


def rule(coin, name, col):
    t = pd.read_csv(ROOT / "results" / "multiple_testing.csv")
    return float(t[(t.coin == coin) & (t.rule == name)][col].iloc[0])


def pct(v, digits=1):
    return f"{100 * v:.{digits}f}\\%"


def interval(name, section, number, digits=1):
    lo, hi = (stat(name, section, number, c) for c in ("low", "high"))
    return f"[{lo:.{digits}f}, {hi:.{digits}f}]"


HOLD, ETH = "statistics_holdout", "statistics_all_eth"
BAND = "trading: outside realistic models"
PROFIT = "profit per trade (cents per $1 bet)"

CLAIMS = {
    "Bitcoin mean gap from the reflection formula": f"{stat(HOLD, 'headline', 'average gap from simple formula (pts)'):.2f}",
    "Bitcoin outside the bounds after costs": pct(stat(HOLD, "headline", "outside model-free limits")),
    "Bitcoin outside the model band": pct(stat(HOLD, "headline", "outside realistic models")),
    "Bitcoin band violations that are too high": f"{100 * stat(HOLD, 'headline', 'share of band violations that are too high'):.0f}\\%",
    "Bitcoin market Brier score": f"{stat(HOLD, 'brier', 'Brier market'):.3f}",
    "Ethereum outside the bounds after costs": pct(stat(ETH, "headline", "outside model-free limits")),
    "Ethereum outside the model band": pct(stat(ETH, "headline", "outside realistic models")),
    "Ethereum band violations that are too high": f"{100 * stat(ETH, 'headline', 'share of band violations that are too high'):.0f}\\%",
    "Ethereum band-trading profit": f"{stat(ETH, BAND, PROFIT):.1f} cents per \\$1 bet {interval(ETH, BAND, PROFIT)}",
    "Bitcoin share with no costs": pct(row("sensitivity_ci", "no costs at all")),
    "Bitcoin share with the spread only": pct(row("sensitivity_ci", "spread only (no hedge or funding cost)")),
    "Ethereum share with no costs": pct(row("sensitivity_ci_eth", "no costs at all")),
    "Bitcoin share with the measured hedge cost": (
        f"{pct(row('hedge_cost', 'measured hedge cost'), 2)} "
        f"[{100 * row('hedge_cost', 'measured hedge cost', 'low'):.2f}, "
        f"{100 * row('hedge_cost', 'measured hedge cost', 'high'):.2f}]"),
    "Ethereum share with the measured hedge cost": pct(row("hedge_cost_eth", "measured hedge cost"), 2),
    "Bitcoin share with the measured hedge and no funding": pct(row("hedge_cost", "measured hedge cost, no funding charge")),
    "raw p-value of the Ethereum band rule": f"{rule('Ethereum', 'outside realistic models', 'p_raw'):.3f}",
    "Holm p-value of the Ethereum band rule": f"{rule('Ethereum', 'outside realistic models', 'p_holm'):.3f}",
    "Romano-Wolf p-value of the Ethereum band rule": f"$p = {rule('Ethereum', 'outside realistic models', 'p_romano_wolf'):.3f}$",
}


@pytest.mark.parametrize("claim", list(CLAIMS))
def test_paper_states_the_saved_result(claim):
    assert CLAIMS[claim] in PAPER, f"{claim}: expected '{CLAIMS[claim]}' in paper.tex"
