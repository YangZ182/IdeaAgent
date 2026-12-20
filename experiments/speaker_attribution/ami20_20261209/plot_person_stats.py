"""Plot observed person coverage and extra-cluster rate against ideal baselines."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


BASE = Path(__file__).resolve().parent
OUT = BASE / "meeting-figures"
BLUE = "#4a7db3"
GREEN = "#5f9f7a"
GRAY = "#7a8089"
INK = "#2f3437"


def main():
    summary = json.loads((BASE / "meeting-results/person_detection_summary.json").read_text(encoding="utf-8"))["summary"]
    values = [summary["person_recall"] * 100, summary["extra_fraction_of_output"] * 100]
    baselines = [100, 0]
    plt.rcParams.update({"font.family": "Arial", "font.size": 11,
                         "text.color": INK, "axes.labelcolor": INK,
                         "axes.edgecolor": INK, "xtick.color": INK,
                         "ytick.color": INK, "svg.fonttype": "none", "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(6.8, 5), layout="constrained")
    bars = ax.bar([0, 1], values, width=0.5, color=[BLUE, GREEN], zorder=2)
    for x, baseline in enumerate(baselines):
        ax.plot([x - 0.34, x + 0.34], [baseline, baseline],
                color=GRAY, linestyle=(0, (4, 3)), linewidth=1.5, zorder=3)
        ax.annotate(f"Baseline {baseline}%", (x, baseline),
                    xytext=(0, 8 if baseline else -10), textcoords="offset points",
                    ha="center", va="bottom" if baseline else "top", color=GRAY, fontsize=10)
    ax.text(0, values[0] - 8, f"{values[0]:.2f}%", ha="center", va="top", color="white", fontsize=13)
    ax.annotate(f"{values[1]:.2f}%", (1, values[1]), xytext=(0, 6),
                textcoords="offset points", ha="center", va="bottom", color=INK, fontsize=13)
    ax.set_xticks([0, 1], [f"Person coverage\n({summary['matched_people']}/{summary['true_people']})",
                           f"Extra speakers\n({summary['extra_clusters']}/{summary['system_speakers']})"])
    ax.set_ylabel("Rate (%)")
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylim(-10, 112)
    ax.set_xlim(-0.6, 1.6)
    ax.spines[["top", "right", "bottom"]].set_visible(False)
    ax.tick_params(axis="x", length=0, pad=8)
    ax.grid(axis="y", color=GRAY, alpha=0.15, linewidth=0.6)
    ax.set_axisbelow(True)
    assert [p.get_height() for p in bars] == values and not ax.get_title()
    OUT.mkdir(exist_ok=True)
    for suffix in ("png", "svg", "pdf"):
        fig.savefig(OUT / f"person_detection_stats.{suffix}", dpi=240, bbox_inches="tight")
    plt.close(fig)
    print(f"Person coverage: {values[0]:.2f}% (baseline 100%); extra speakers: {values[1]:.2f}% (baseline 0%)")


if __name__ == "__main__":
    main()
