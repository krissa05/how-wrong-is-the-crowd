"""Figures for the paper, from the small files in app_data/.   python paper/figures.py"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).parent
BLUE, ORANGE, GREY, INK, INK2 = "#3F7FD9", "#D1603D", "#8A8A8A", "#191919", "#666666"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False})


def example_bet():
    h = pd.read_parquet(ROOT / "app_data" / "hours.parquet")
    b = pd.read_parquet(ROOT / "app_data" / "bets.parquet")
    bet = b[(b.month == "2026-03") & (b.title == "Will Bitcoin dip to $65,000 in March?")].iloc[0]
    x = h[(h.month == "2026-03") & (h.condition_id == bet.condition_id)].sort_values("H")
    fig, ax = plt.subplots(figsize=(6.4, 2.6))
    ax.fill_between(x.H, 100 * x.lower, 100 * x.upper, step="post", color=BLUE, alpha=0.15, lw=0, label="Model-free limits")
    ax.fill_between(x.H, 100 * x.band_low, 100 * x.band_high, step="post", color=BLUE, alpha=0.55, lw=0,
                    label="Range of Heston, Bates, local vol.")
    ax.plot(x.H, 100 * x.simple, color=GREY, lw=1, ls=(0, (4, 3)), label="Textbook formula")
    ax.plot(x.H, 100 * x.market, color=ORANGE, lw=1.4, label="Market price")
    ax.set_ylabel("Price (cents per \\$1)")
    ax.set_ylim(0, 100)
    ax.grid(axis="y", color="#E6E6E6", lw=0.6)
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
    ax.legend(frameon=False, ncol=4, fontsize=7.5, loc="upper center", bbox_to_anchor=(0.5, 1.16))
    fig.tight_layout()
    fig.savefig(OUT / "fig_example.pdf")


def holdout():
    s = json.loads((ROOT / "app_data" / "summary.json").read_text())
    rows = [("Outside model-free limits", "headline | outside model-free limits"),
            ("Outside realistic-model band", "headline | outside realistic models"),
            ("Different from Black-Scholes", "headline | off Black-Scholes")]
    fig, axes = plt.subplots(1, 3, figsize=(6.4, 1.9), sharey=True)
    for ax, (label, key) in zip(axes, rows):
        for i, (m, name, color) in enumerate([("2026-03", "March", BLUE), ("2026-02", "February", ORANGE)]):
            est, lo, hi = (100 * v for v in s[m]["intervals"][key])
            ax.plot([lo, hi], [i, i], color=color, lw=2, solid_capstyle="round")
            ax.plot(est, i, "o", color=color, ms=6, mec="white", mew=1.5)
            ax.annotate(f"{est:.1f}%", (est, i), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=7.5,
                        color=INK)
        ax.set_title(label, fontsize=8.5, color=INK)
        ax.set_xlim(left=0)
        ax.set_ylim(-0.7, 1.7)
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(3))
        ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(decimals=1 if ax is axes[0] else 0))
        ax.grid(axis="x", color="#E6E6E6", lw=0.6)
    axes[0].set_yticks([0, 1], ["March\n(design)", "February\n(holdout)"])
    fig.tight_layout()
    fig.savefig(OUT / "fig_holdout.pdf")


if __name__ == "__main__":
    example_bet()
    holdout()
