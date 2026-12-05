"""Plots for the scored E3-01 run, from data/E3_daily.csv (run after `python -m eq.e3`, needs matplotlib).

    ../.venv-ft/bin/python -I eq/e3_plots.py     # writes reports/e3/{equity,drawdown,exposure,turnover}.png
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "e3"
BG, PANEL, TEXT, MUTED, GRID = "#10151c", "#161f29", "#e8eef4", "#9aa8b6", "#2a3848"
CYAN, AMBER, RED, GREEN = "#6fd3e3", "#ffc56b", "#ff8f8f", "#8fdca4"


def style(ax, title):
    ax.set_facecolor(PANEL)
    ax.set_title(title, color=TEXT, loc="left", fontsize=13, fontweight="bold", fontfamily="monospace")
    ax.tick_params(colors=MUTED, labelsize=9)
    for s in ax.spines.values():
        s.set_color(GRID)
    ax.grid(color=GRID, linewidth=0.6, alpha=0.7)


def fig():
    f, ax = plt.subplots(figsize=(10, 4.2), dpi=150)
    f.patch.set_facecolor(BG)
    return f, ax


def save(f, ax, name):
    leg = ax.get_legend()
    if leg:
        leg.get_frame().set_facecolor(PANEL)
        leg.get_frame().set_edgecolor(GRID)
        for t in leg.get_texts():
            t.set_color(TEXT)
    f.tight_layout()
    f.savefig(OUT / name, facecolor=BG)
    plt.close(f)


def main():
    d = pd.read_csv(ROOT / "data" / "E3_daily.csv", index_col=0, parse_dates=True)
    res = json.loads((ROOT / "data" / "E3_result.json").read_text())
    OUT.mkdir(parents=True, exist_ok=True)

    f, ax = fig()
    ax.fill_between(d.index, d["random_p05"], d["random_p95"], color=MUTED, alpha=0.18, label="random timing 5–95%")
    for col, lab, colr, lw in [("overlay_equity", "overlay", CYAN, 2.0), ("fixed_equity", "fixed 25×4", AMBER, 1.5),
                               ("matched_equity", "exposure-matched (ex-post)", GREEN, 1.0),
                               ("spy60_equity", "SPY 60 / T-bills 40", RED, 1.0)]:
        ax.plot(d.index, d[col], color=colr, lw=lw, label=lab)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.1f}"))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.1f}"))
    style(ax, f"ALIGNED EQUITY  (5 bps, from 1.0 on 2005-09-01)  verdict: {res['verdict']}")
    ax.legend(loc="upper left", fontsize=8)
    save(f, ax, "equity.png")

    f, ax = fig()
    for col, lab, colr in [("overlay_equity", "overlay", CYAN), ("fixed_equity", "fixed 25×4", AMBER)]:
        e = np.concatenate([[1.0], d[col].to_numpy()])
        dd = (e / np.maximum.accumulate(e) - 1)[1:]
        ax.fill_between(d.index, dd, 0, color=colr, alpha=0.25)
        ax.plot(d.index, dd, color=colr, lw=1.2, label=f"{lab}  max {dd.min():.1%}")
    style(ax, "DRAWDOWN  (5 bps)")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.legend(loc="lower left", fontsize=8)
    save(f, ax, "drawdown.png")

    f, ax = fig()
    ax.fill_between(d.index, d["sleeves_on"] * 0.25, step="post", color=CYAN, alpha=0.35, label="sleeves invested × 25%")
    ax.plot(d.index, d["overlay_exposure"], color=CYAN, lw=0.8, label="drifting ETF exposure")
    ax.axhline(res["matched_exposure"], color=AMBER, lw=1.2, ls="--", label=f"average x̄ {res['matched_exposure']:.2f}")
    ax.set_ylim(0, 1.05)
    style(ax, "EXPOSURE  (overlay)")
    ax.legend(loc="lower left", fontsize=8)
    save(f, ax, "exposure.png")

    f, ax = fig()
    t = d[(d["overlay_traded"] > 0) | (d["fixed_traded"] > 0)]
    off = pd.Timedelta(days=6)
    ax.bar(t.index - off, t["fixed_traded"], width=11, color=AMBER, alpha=0.85, label="fixed 25×4 (entry, then drift only)")
    ax.bar(t.index + off, t["overlay_traded"], width=11, color=CYAN, label="overlay traded weight (switches + drift)")
    ax2 = ax.twinx()
    drag5 = (t["overlay_traded"] * 5e-4).cumsum()
    ax2.plot(t.index, drag5, color=GREEN, lw=1.2, label="cumulative cost drag at 5 bps")
    ax2.plot(t.index, drag5 * 2, color=RED, lw=1.0, ls="--", label="at 10 bps")
    ax2.tick_params(colors=MUTED, labelsize=9)
    ax2.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=1))
    style(ax, "TURNOVER  (monthly traded weight)")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8)
    save(f, ax, "turnover.png")
    print("wrote", sorted(p.name for p in OUT.glob("*.png")))


if __name__ == "__main__":
    main()
