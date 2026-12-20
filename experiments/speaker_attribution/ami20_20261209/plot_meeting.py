"""Plot per-meeting person recovery and speaker counts from saved CSV results."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MaxNLocator


BASE = Path(__file__).resolve().parent
RESULTS = BASE / "meeting-results" / "meetings.csv"
OUT = BASE / "meeting-figures"
BLUE = "#4a7db3"
SAGE = "#5f9f7a"
GRAY = "#7a8089"
INK = "#2f3437"

plt.rcParams.update({
    "font.family": "Arial",
    "font.size": 10,
    "axes.labelsize": 11,
    "axes.labelcolor": INK,
    "axes.edgecolor": INK,
    "text.color": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "axes.linewidth": 0.8,
    "legend.fontsize": 9,
    "legend.frameon": False,
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
    "savefig.facecolor": "white",
})


def read_meetings():
    with RESULTS.open(encoding="utf-8-sig", newline="") as handle:
        return sorted(csv.DictReader(handle), key=lambda row: row["meeting"])


def style_axis(ax, rows):
    x = np.arange(len(rows))
    ax.set_xticks(x, [row["meeting"] for row in rows], rotation=50, ha="right")
    ax.tick_params(axis="x", labelsize=8.5)
    ax.tick_params(length=3, width=0.7)
    ax.set_xlim(-0.7, len(rows) - 0.3)
    ax.set_xlabel("Meeting")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRAY, alpha=0.18, linewidth=0.6)


def draw_person_recovery(ax, rows):
    x = np.arange(len(rows))
    width = 0.35
    scorable = np.array([row["voice_scorable"].lower() in ("true", "1") for row in rows])
    identity = np.array([float(row["identity_people_rate"]) * 100 for row, valid in zip(rows, scorable) if valid])
    clear = np.array([float(row["people_rate"]) * 100 for row, valid in zip(rows, scorable) if valid])
    ax.plot(np.vstack((x[scorable] - width / 2, x[scorable] + width / 2)),
            np.vstack((identity, clear)), color=GRAY, linewidth=1.1, alpha=0.65, zorder=2)
    for key, offset, color, label in (
        ("identity_people_rate", -width / 2, BLUE, "Identity match"),
        ("people_rate", width / 2, SAGE, "Clear match"),
    ):
        values = np.array([float(row[key]) * 100 for row, valid in zip(rows, scorable) if valid])
        ax.scatter(x[scorable] + offset, values, s=42, color=color,
                   edgecolor=INK, linewidth=0.6, zorder=3, label=label)
    if (~scorable).any():
        ax.scatter(x[~scorable], np.zeros((~scorable).sum()), color=GRAY,
                   marker="x", s=48, linewidths=1.8, clip_on=False,
                   zorder=3, label="Missing embeddings")
    ax.set_ylim(0, 105)
    ax.set_yticks(np.arange(0, 101, 20))
    ax.set_ylabel("Matched people (%)")
    ax.legend(ncol=3, loc="lower right", bbox_to_anchor=(1, 1.01), borderaxespad=0)
    style_axis(ax, rows)


def draw_speaker_counts(ax, rows):
    x = np.arange(len(rows))
    width = 0.35
    truth = np.array([int(row["true_people"]) for row in rows])
    prediction = np.array([int(row["predicted_clusters"]) for row in rows])
    ax.plot(np.vstack((x - width / 2, x + width / 2)), np.vstack((truth, prediction)),
            color=GRAY, linewidth=1.1, alpha=0.65, zorder=2)
    ax.scatter(x - width / 2, truth, s=42, color=SAGE,
               edgecolor=INK, linewidth=0.6, zorder=3, label="True people")
    ax.scatter(x + width / 2, prediction, s=42, color=BLUE,
               edgecolor=INK, linewidth=0.6, zorder=3, label="Predicted clusters")
    ax.set_ylim(0, max(truth.max(), prediction.max()) + 0.6)
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_ylabel("Speaker count")
    ax.legend(ncol=2, loc="lower right", bbox_to_anchor=(1, 1.01), borderaxespad=0)
    style_axis(ax, rows)


def save_figure(fig, name):
    for suffix in ("png", "svg", "pdf"):
        fig.savefig(OUT / f"{name}.{suffix}", dpi=240, bbox_inches="tight")
    plt.close(fig)


def main():
    rows = read_meetings()
    OUT.mkdir(exist_ok=True)
    for draw, name in (
        (draw_person_recovery, "figure1_person_recovery"),
        (draw_speaker_counts, "figure2_speaker_counts"),
    ):
        fig, ax = plt.subplots(figsize=(12, 4.7), layout="constrained")
        draw(ax, rows)
        save_figure(fig, name)
    fig, axes = plt.subplots(2, 1, figsize=(12, 9.4), layout="constrained")
    draw_person_recovery(axes[0], rows)
    draw_speaker_counts(axes[1], rows)
    fig.savefig(OUT / "overview.png", dpi=240, bbox_inches="tight")
    plt.close(fig)
    print("Figures written to", OUT)


if __name__ == "__main__":
    main()
