"""Plot the four AMI speaker-evaluation figures from frozen scoring outputs."""

import csv
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MaxNLocator


BASE = Path(__file__).resolve().parent
RESULTS = BASE / "results"
OUT = BASE / "figures"
BLUE = "#4a7db3"
SAGE = "#5f9f7a"
TAN = "#d1a94f"
SLATE = "#b9c9dd"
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


def read_csv(name):
    with (RESULTS / name).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def style_axis(ax, grid="y"):
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis=grid, color=SLATE, alpha=0.35, linewidth=0.6)
    ax.tick_params(length=3, width=0.7)


def save_figure(fig, name):
    for suffix in ("png", "svg", "pdf"):
        fig.savefig(OUT / f"{name}.{suffix}", dpi=240, bbox_inches="tight")
    plt.close(fig)


def figure_a(rows):
    rows = sorted(rows, key=lambda row: row["meeting"])
    fig, ax = plt.subplots(figsize=(12, 4.7), layout="constrained")
    x = np.arange(len(rows))
    bottom = np.zeros(len(rows))
    for key, label, color in (
        ("miss_rate", "Miss", SLATE),
        ("false_alarm_rate", "False alarm", TAN),
        ("confusion_rate", "Confusion", BLUE),
    ):
        values = np.array([float(row[key]) for row in rows]) * 100
        ax.bar(x, values, bottom=bottom, width=0.72, color=color,
               edgecolor="white", linewidth=0.4, label=label)
        bottom += values
    ax.set_xticks(x, [row["meeting"] for row in rows], rotation=50, ha="right")
    ax.tick_params(axis="x", labelsize=8)
    ax.set_xlim(-0.7, len(rows) - 0.3)
    ax.set_ylim(0, max(10, float(bottom.max()) * 1.12))
    ax.set_xlabel("Meeting")
    ax.set_ylabel("Diarization error rate (%)")
    ax.legend(ncol=3, loc="lower right", bbox_to_anchor=(1, 1.01), borderaxespad=0)
    style_axis(ax)
    return fig


def figure_b(examples):
    fig, axes = plt.subplots(len(examples) * 2, 1, figsize=(12, 6.8),
                             layout="constrained", squeeze=False)
    palette = [BLUE, SAGE, TAN, SLATE, GRAY, INK]
    for index, example in enumerate(examples):
        labels = list(dict.fromkeys(example.get("speakers", []) + sorted({
            segment["speaker"]
            for key in ("reference", "prediction")
            for segment in example[key]
        })))
        colors = {label: palette[i % len(palette)] for i, label in enumerate(labels)}
        start, end = example["start_seconds"], example["end_seconds"]
        for offset, (key, name) in enumerate((("reference", "Ref."), ("prediction", "Pred."))):
            ax = axes[index * 2 + offset, 0]
            for speaker_index, label in enumerate(labels):
                intervals = []
                for segment in example[key]:
                    if segment["speaker"] != label:
                        continue
                    left = max(start, segment["start"])
                    right = min(end, segment["end"])
                    if right > left:
                        intervals.append((left / 60, (right - left) / 60))
                ax.broken_barh(intervals, (speaker_index - 0.32, 0.64),
                               facecolors=colors[label], edgecolors="none")
            ax.set_yticks(range(len(labels)), labels)
            ax.tick_params(axis="y", labelsize=8)
            ax.set_ylim(len(labels) - 0.5, -0.5)
            ax.set_xlim(start / 60, end / 60)
            ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
            ax.set_ylabel(f"{example['meeting']}\n{name} speaker", fontsize=9)
            if offset == 0:
                ax.tick_params(axis="x", labelbottom=False)
            else:
                ax.set_xlabel("Time (min)")
            style_axis(ax, grid="x")
    return fig


def figure_c(rows, threshold):
    test = [row for row in rows if row["partition"] == "test"]
    same = np.array([float(row["score"]) for row in test if row["same"].lower() in ("true", "1")])
    different = np.array([float(row["score"]) for row in test if row["same"].lower() in ("false", "0")])
    if not len(same) or not len(different):
        raise ValueError("The test set must contain both same- and different-speaker pairs.")
    fig, ax = plt.subplots(figsize=(6.8, 4.7), layout="constrained")
    bins = np.linspace(-1, 1, 41)
    for values, color, label in ((same, SAGE, "Same speaker"),
                                 (different, TAN, "Different speakers")):
        ax.hist(values, bins=bins, weights=np.full(len(values), 100 / len(values)),
                histtype="stepfilled", color=color, alpha=0.55, label=label)
        ax.hist(values, bins=bins, weights=np.full(len(values), 100 / len(values)),
                histtype="step", color=color, linewidth=1.1)
    ax.axvline(threshold, color=GRAY, linestyle="--", linewidth=1.2,
               label=rf"$\tau={threshold:.2f}$")
    ax.set_xlim(-1, 1)
    ax.set_ylim(bottom=0)
    ax.set_xlabel("Cosine similarity")
    ax.set_ylabel("Pairs within each class (%)")
    ax.legend(loc="upper left")
    style_axis(ax)
    return fig


def figure_d(rows, operating_point):
    fig, ax = plt.subplots(figsize=(6.8, 4.7), layout="constrained")
    far = np.array([float(row["far"]) for row in rows]) * 100
    recall = np.array([float(row["recall"]) for row in rows]) * 100
    ax.plot(far, recall, color=BLUE, linewidth=1.8)
    point = operating_point["test"]
    ax.scatter(float(point["far"]) * 100, float(point["recall"]) * 100,
               s=45, color=SAGE, edgecolor=INK, linewidth=0.7,
               zorder=3, clip_on=False, label="Fixed threshold")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_xlabel("False acceptance rate (%)")
    ax.set_ylabel("Same-speaker recall (%)")
    ax.legend(loc="lower right")
    style_axis(ax, grid="both")
    return fig


def main():
    OUT.mkdir(exist_ok=True)
    operating_point = json.loads((RESULTS / "operating_point.json").read_text(encoding="utf-8"))
    timeline = json.loads((RESULTS / "timeline.json").read_text(encoding="utf-8"))
    figures = [
        (figure_a(read_csv("der_by_meeting.csv")), "figure_a_der"),
        (figure_b(timeline["examples"]), "figure_b_timeline"),
        (figure_c(read_csv("pairs.csv"), float(operating_point["threshold"])), "figure_c_scores"),
        (figure_d(read_csv("roc.csv"), operating_point), "figure_d_roc"),
    ]
    for fig, name in figures:
        save_figure(fig, name)
    print("Figures written to", OUT)


if __name__ == "__main__":
    main()
