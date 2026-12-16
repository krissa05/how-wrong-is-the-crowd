"""Figures for the IEEE-format paper, from app_data/ and web/json/.   python paper/figures.py

IEEE column width is 3.5 in; text in figures is Times, 8 pt, and every series is told apart
by line style or marker as well as colour, so the figures survive greyscale printing.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).parent
COL = 3.5                                       # IEEE single-column width, inches
BLUE, ORANGE, GREY, INK = "#2F5FA8", "#C2650F", "#7A7A7A", "#000000"
plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "Times", "Nimbus Roman", "DejaVu Serif"],
    "mathtext.fontset": "stix", "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "legend.fontsize": 7,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.linewidth": 0.6, "xtick.major.width": 0.6,
    "ytick.major.width": 0.6, "axes.edgecolor": INK, "axes.spines.top": False, "axes.spines.right": False,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.02, "pdf.fonttype": 42,
})
MONTHS = [("2026-03", "March 2026 (design)"), ("holdout", "Holdout months")]       # the two samples compared


def example_bet():
    h = pd.read_parquet(ROOT / "app_data" / "hours.parquet")
    b = pd.read_parquet(ROOT / "app_data" / "bets.parquet")
    bet = b[(b.month == "2026-03") & (b.title == "Will Bitcoin dip to $65,000 in March?")].iloc[0]
    x = h[(h.month == "2026-03") & (h.condition_id == bet.condition_id)].sort_values("H")
    fig, ax = plt.subplots(figsize=(COL, 2.05))
    ax.fill_between(x.H, 100 * x.lower, 100 * x.upper, step="post", color=BLUE, alpha=0.16, lw=0,
                    label="Model-free bounds")
    ax.fill_between(x.H, 100 * x.band_low, 100 * x.band_high, step="post", color=BLUE, alpha=0.6, lw=0,
                    label="Model band")
    ax.plot(x.H, 100 * x.simple, color=GREY, lw=0.8, ls=(0, (3, 2)), label="Reflection formula")
    ax.plot(x.H, 100 * x.market, color=ORANGE, lw=0.9, label="Market price")
    ax.set_ylabel("Price (cents per \\$1)")
    ax.set_ylim(0, 100)
    ax.grid(axis="y", color="#DDDDDD", lw=0.4)
    ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%d %b"))
    ax.xaxis.set_major_locator(matplotlib.dates.DayLocator(bymonthday=[1, 8, 15, 22, 29]))
    ax.legend(frameon=False, ncol=2, loc="upper center", bbox_to_anchor=(0.5, 1.3), handlelength=1.8, columnspacing=1.2)
    fig.savefig(OUT / "fig_example.pdf")


def ladder():
    ins = json.loads((ROOT / "web" / "json" / "insights.json").read_text())
    s = json.loads((ROOT / "app_data" / "summary.json").read_text())
    tests = [("Reflection formula", "off_simple", None), ("Black–Scholes", "off_bs", "headline | off Black-Scholes"),
             ("Model band", "outside_models", "headline | outside realistic models"),
             ("Model-free bounds", "outside_limits", "headline | outside model-free limits")]
    fig, ax = plt.subplots(figsize=(COL, 1.75))
    y = np.arange(len(tests))
    for j, ((m, name), color, hatch) in enumerate(zip(MONTHS, [BLUE, ORANGE], ["", "////"])):
        vals = [100 * ins[m]["ladder"][k] for _, k, _ in tests]
        ax.barh(y + (j - 0.5) * 0.36, vals, height=0.34, color=color if j == 0 else "white", edgecolor=color,
                hatch=hatch, lw=0.7, label=name)
        for i, (_, k, key) in enumerate(tests):
            right = vals[i]
            if key:
                _, lo, hi = (100 * v for v in s[m]["intervals"][key])
                ax.plot([lo, hi], [i + (j - 0.5) * 0.36] * 2, color=INK, lw=0.7)
                right = max(right, hi)
            ax.annotate(f"{vals[i]:.1f}%", (right + 1.2, i + (j - 0.5) * 0.36), va="center", fontsize=6.5)
    ax.set_yticks(y, [t for t, _, _ in tests])
    ax.invert_yaxis()
    ax.set_xlim(0, 60)
    ax.set_xlabel("Bet-hours flagged as mispriced after costs (%)")
    ax.grid(axis="x", color="#DDDDDD", lw=0.4)
    ax.legend(frameon=False, loc="lower right", handlelength=1.4)
    fig.savefig(OUT / "fig_ladder.pdf")


def longshots():
    ins = json.loads((ROOT / "web" / "json" / "insights.json").read_text())
    fig, ax = plt.subplots(figsize=(COL, 1.8))
    for (m, name), color, marker, ls in zip(MONTHS, [BLUE, ORANGE], ["o", "s"], ["-", (0, (3, 2))]):
        L = [r for r in ins[m]["longshots"] if r["bet_hours"] >= 40]
        mid = [(r["lo"] + r["hi"]) / 2 for r in L]
        ratio = [r["market"] / r["models"] for r in L]
        ax.plot(mid, ratio, color=color, marker=marker, ms=3.2, lw=0.9, ls=ls, label=name,
                mfc=color if marker == "o" else "white")
    ax.axhline(1, color=GREY, lw=0.6, ls=":")
    ax.set_xscale("log")
    ax.set_xticks([1, 2, 5, 10, 20, 50, 90], ["1", "2", "5", "10", "20", "50", "90"])
    ax.set_xlabel("Market price bucket (cents, log scale)")
    ax.set_ylabel("Market / model-band midpoint")
    ax.grid(color="#DDDDDD", lw=0.4)
    ax.legend(frameon=False, loc="upper right")
    fig.savefig(OUT / "fig_longshots.pdf")


def holdout():
    """Every month on its own, the design month marked, with the holdout months pooled at the bottom."""
    s = json.loads((ROOT / "app_data" / "summary.json").read_text())
    months = sorted(m for m in s if m not in ("all", "holdout"))
    rows = months + ["holdout"]
    names = [pd.Timestamp(m).strftime("%b. %Y") for m in months] + ["Holdout, pooled"]
    panels = [("Outside bounds", "headline | outside model-free limits"),
              ("Outside model band", "headline | outside realistic models"),
              ("Too high, of those", "headline | share of band violations that are too high")]
    fig, axes = plt.subplots(1, 3, figsize=(COL, 1.95), sharey=True)
    for ax, (label, key) in zip(axes, panels):
        for i, m in enumerate(rows):
            color, marker = (BLUE, "o") if m == "2026-03" else (INK, "D") if m == "holdout" else (ORANGE, "s")
            est, lo, hi = (100 * v for v in s[m]["intervals"][key])
            ax.plot([lo, hi], [i, i], color=color, lw=1.1, solid_capstyle="butt")
            ax.plot(est, i, marker, color=color, ms=3.4, mec=INK, mew=0.4)
        ax.axhline(len(months) - 0.5, color=GREY, lw=0.5)
        ax.set_title(label, fontsize=7.5)
        ax.set_ylim(len(rows) - 0.4, -0.6)
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(3))
        ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(decimals=0))
        ax.grid(axis="x", color="#DDDDDD", lw=0.4)
    axes[0].set_xlim(0, 5)
    axes[1].set_xlim(left=0)
    axes[2].set_xlim(0, 100)
    axes[2].axvline(50, color=GREY, lw=0.6, ls=":")
    axes[0].set_yticks(range(len(rows)), names)
    fig.subplots_adjust(wspace=0.18)
    fig.savefig(OUT / "fig_holdout.pdf")


if __name__ == "__main__":
    example_bet()
    ladder()
    longshots()
    holdout()
