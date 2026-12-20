"""Render the two-method AskBench accuracy and coverage figure."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.ticker import PercentFormatter


METHODS = {
    "llm": ("普通 LLM", "#496481"),
    "ideaagent": ("IdeaAgent", "#007B70"),
}
METRICS = {
    "ask_accuracy": ("A", "AskBench · AskMind", "Accuracy", "最终答案正确率"),
    "ask_coverage": ("B", "AskBench · AskMind", "Coverage", "作答前覆盖全部必需信息"),
    "disco_ce_a": ("C", "DiscoBench", "CE-A", "澄清问题正确率"),
    "disco_ce_b": ("D", "DiscoBench", "CE-B", "正确澄清并推进检查点"),
}


def is_rate(value):
    return type(value) in (int, float) and 0 <= value <= 1


def read_results(path):
    results = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(results, dict) or set(results) - METHODS.keys():
        raise ValueError("结果文件的顶层仅支持 llm 和 ideaagent。")
    for method, entries in results.items():
        if not isinstance(entries, dict) or set(entries) - METRICS.keys():
            raise ValueError(f"{method} 含无效指标键。")
        for metric, entry in entries.items():
            if entry is None:
                continue
            label = f"{method}.{metric}"
            if not isinstance(entry, dict) or not is_rate(entry.get("estimate")):
                raise ValueError(f"{label} 的 estimate 必须为 0–1 比例。")
            if "ci95" in entry:
                ci = entry["ci95"]
                if (not isinstance(ci, list) or len(ci) != 2
                        or not all(is_rate(value) for value in ci)
                        or not ci[0] <= ci[1]):
                    raise ValueError(f"{label} 的 ci95 必须为有序的 0–1 区间。")
    return results


def plot(results, output_dir):
    font = FontProperties(fname="C:/Windows/Fonts/msyh.ttc")
    plt.rcParams.update({"font.family": font.get_name(), "axes.unicode_minus": False})
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.2), sharey=True)
    fig.subplots_adjust(left=0.105, right=0.965, bottom=0.20, top=0.68,
                        wspace=0.24)
    fig.text(0.105, 0.915, "澄清策略评测", fontsize=22, color="#182736")
    observed = any(entry is not None for entries in results.values() for entry in entries.values())
    subtitle = "普通 LLM 与 IdeaAgent" if observed else "评测图模板 · 实测结果待填"
    fig.text(0.105, 0.84, subtitle, fontsize=11, color="#536477")

    for ax, metric in zip(axes, ("ask_accuracy", "ask_coverage")):
        panel, benchmark, name, description = METRICS[metric]
        ax.text(0, 1.22, f"{panel}   {benchmark}", transform=ax.transAxes,
                fontsize=10, color="#536477")
        ax.set_title(f"{name} · {description}", loc="left", fontsize=12, pad=9)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#e4eaf0", linewidth=0.8)
        ax.set(ylim=(0, 100), xlim=(-0.65, 1.65), yticks=(0, 25, 50, 75, 100))
        ax.yaxis.set_major_formatter(PercentFormatter(xmax=100, decimals=0))
        ax.tick_params(axis="both", length=0, labelsize=9, pad=7, labelleft=True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#c1ccd7")
        ax.set_xticks(range(len(METHODS)), [label for label, _ in METHODS.values()])

        for position, (method, (_, color)) in enumerate(METHODS.items()):
            entries = results.get(method, {})
            entry = entries.get(metric)
            if entry is None:
                ax.text(position, 0.47, "N/A" if metric in entries else "待测",
                        transform=ax.get_xaxis_transform(), ha="center", va="center",
                        color="#536477", fontsize=11,
                        bbox={"facecolor": "white", "edgecolor": "none", "pad": 4})
                continue

            value = entry["estimate"] * 100
            ax.bar(position, value, width=0.48, color=color)
            upper = value
            if "ci95" in entry:
                lower, upper = (bound * 100 for bound in entry["ci95"])
                ax.vlines(position, lower, upper, color="#182736", linewidth=1.3)
                ax.hlines([lower, upper], position - 0.07, position + 0.07,
                          color="#182736", linewidth=1.3)
            height = max(value, upper)
            if height < 90:
                ax.annotate(f"{value:.1f}%", (position, height), xytext=(0, 4),
                            textcoords="offset points", ha="center", fontsize=9, color="#182736")
            else:
                ax.text(position + 0.28, min(height, 96), f"{value:.1f}%", va="center",
                        fontsize=9, color="#182736")

    fig.text(0.105, 0.026, "短线表示 95% 置信区间（如有）。" if observed else
             "完成评测后填入每组比例和 95% 置信区间。", fontsize=9, color="#536477")
    output_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(output_dir / "clarification-benchmark.png", dpi=220)
    fig.savefig(output_dir / "clarification-benchmark.svg")
    fig.savefig(output_dir / "clarification-benchmark.pdf")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        results = read_results(args.results) if args.results else {}
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    plot(results, args.output_dir)
