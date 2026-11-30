"""Static PNG charts with matplotlib (Agg backend, no display needed).

Style: one series per chart, a single blue for categorical bars, a single-hue
sequential ramp for the heatmap, recessive grid and spines, direct value labels
only where they add meaning, text in neutral inks.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

BLUE = "#257de0"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"


def _style(ax):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=TEXT_2, labelsize=9)
    ax.title.set_color(TEXT)


def rfm_segment_chart(summary: pd.DataFrame, path: str | Path) -> Path:
    s = summary.sort_values("pct_revenue")
    fig, ax = plt.subplots(figsize=(7, 3.8), dpi=150)
    bars = ax.barh(s["segment"], s["pct_revenue"], color=BLUE, height=0.6)
    for b, cust in zip(bars, s["customers"]):
        ax.text(b.get_width() + 0.8, b.get_y() + b.get_height() / 2,
                f"{b.get_width():.1f}%  ({cust} customers)", va="center", fontsize=8, color=TEXT_2)
    ax.set_xlabel("Share of revenue (%)", color=TEXT_2, fontsize=9)
    ax.set_title("Revenue share by RFM segment", loc="left", fontsize=11)
    ax.set_xlim(0, max(s["pct_revenue"]) * 1.45)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return Path(path)


def cohort_heatmap(matrix: pd.DataFrame, path: str | Path, sizes: pd.Series | None = None) -> Path:
    data = matrix.drop(columns=0, errors="ignore")
    fig, ax = plt.subplots(figsize=(9, max(3, 0.32 * len(data) + 1.2)), dpi=150)
    cmap = plt.get_cmap("Blues").with_extremes(bad="#f5f5f5")   # grey = not yet observable
    im = ax.imshow(np.ma.masked_invalid(data.values), cmap=cmap, vmin=0, vmax=max(1, np.nanmax(data.values)),
                   aspect="auto")
    ax.set_xticks(range(data.shape[1]), [str(c) for c in data.columns])
    labels = [f"{c} (n={sizes[c]})" for c in data.index] if sizes is not None else list(data.index)
    ax.set_yticks(range(data.shape[0]), labels)   # small cohorts make noisy rows; show n
    ax.set_xlabel("Months since first order", color=TEXT_2, fontsize=9)
    ax.set_ylabel("Acquisition cohort", color=TEXT_2, fontsize=9)
    ax.set_title("Cohort retention (% of cohort ordering again)", loc="left", fontsize=11)
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cb.ax.tick_params(labelsize=8, colors=TEXT_2)
    cb.outline.set_visible(False)
    _style(ax)
    for spine in ax.spines.values():
        spine.set_visible(False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return Path(path)


def clv_histogram(hist: pd.DataFrame, path: str | Path) -> Path:
    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=150)
    vals = hist["historical_clv"]
    ax.hist(vals, bins=30, color=BLUE, edgecolor="white", linewidth=1)
    med = float(vals.median())
    ax.axvline(med, color=TEXT_2, linewidth=1, linestyle="--")
    ax.text(med, ax.get_ylim()[1] * 0.95, f"  median {med:,.0f}", color=TEXT_2, fontsize=8, va="top")
    ax.set_xlabel("Historical CLV (gross margin to date)", color=TEXT_2, fontsize=9)
    ax.set_ylabel("Customers", color=TEXT_2, fontsize=9)
    ax.set_title("Distribution of historical customer value", loc="left", fontsize=11)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return Path(path)
