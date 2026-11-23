"""Batch evaluation for minimal agent runs: metrics and figures 1, 3, 4, 5, 6."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import requests
from matplotlib import font_manager
from matplotlib.text import Text

PROJECT_DIR = Path(__file__).resolve().parent
UNKNOWN_SPEAKER = "未识别"

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
BLUE = "#2a78d6"
BLUE_LIGHT = "#cde2fb"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
GOOD, WARNING, SERIOUS, CRITICAL = "#0ca30c", "#fab219", "#ec835a", "#d03b3b"
ORDINAL = ["#86b6ef", "#5598e7", "#3987e5", "#1c5cab"]

font_manager.fontManager.addfont("C:/Windows/Fonts/msyh.ttc") if Path("C:/Windows/Fonts/msyh.ttc").is_file() else None
plt.rcParams.update({
    "font.sans-serif": ["Microsoft YaHei", "DejaVu Sans"],
    "font.family": "sans-serif",
    "axes.unicode_minus": False,
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": INK2,
    "xtick.color": MUTED,
    "ytick.color": INK2,
    "text.color": INK,
})

TYPE_RULES = [
    ("预印本", ["arxiv.org", "biorxiv.org", "medrxiv.org", "ssrn.com", "researchgate.net", "openreview.net"]),
    ("学术文献", ["doi.org", "ieeexplore.ieee.org", "sciencedirect.com", "springer", "dl.acm.org", "acm.org",
                "semanticscholar.org", "pubmed", "ncbi.nlm.nih.gov", "nature.com", "mdpi.com", "wiley",
                "tandfonline.com", "cambridge.org", "jstor.org", "proquest.com", "core.ac.uk", "zenodo.org",
                "koreascience.kr", "ncku.edu.tw", "ncl.edu.tw", "books.google", "aclweb.org", "usenix.org",
                "frontiersin.org", "plos.org", "igi-global.com", "editora.uemg.br"]),
    ("机构/标准", [".gov", ".edu", ".ac.", "iso.org", "who.int", "europa.eu", "un.org", "oecd.org", "ofcom.org.uk"]),
    ("电商/产品页", ["amazon.", "ebay.", "bestbuy.", "made-in-china", "madeinchina", "alibaba", "aliexpress",
                  "accio.com", "hktdc", "bossgoo", "dragaovirtual", "walmart.", "etsy.", "remotec.com.hk",
                  "yanmee.com", "corelmould.com", "teamrapidtooling.com", "protoshopinc.com", "mouser.com",
                  "fccid.io", "patentimages", "docketalarm"]),
    ("媒体/博客", ["makeuseof", "circuit.rocks", "theverge", "techradar", "cnet", "wired", "medium.com",
                "reddit.com", "youtube.com", "blog", "ux-design-awards"]),
]


def classify(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    for label, needles in TYPE_RULES:
        if any(needle in host or needle in url.lower() for needle in needles):
            return label
    return "其他"


def read_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def run_code(folder: Path) -> str:
    name = folder.name
    if name.startswith("ami-"):
        name = name[4:]
    return re.sub(r"^([a-z]+)", lambda match: match.group(1).upper(), name)


def load_run(folder: Path) -> dict | None:
    chunks = read_json(folder / "input.json", None)
    if not chunks:
        print(f"跳过 {folder}：缺少 input.json")
        return None
    research = read_json(folder / "research.json", {})
    tasks = research.get("tasks") or []
    duration = chunks[-1]["end_timestamp"] - chunks[0]["start_timestamp"]
    speakers = {c.get("speaker") or UNKNOWN_SPEAKER for c in chunks}
    unknown = [c for c in chunks if (c.get("speaker") or UNKNOWN_SPEAKER) == UNKNOWN_SPEAKER]
    unknown_seconds = sum(c.get("duration_seconds") or (c["end_timestamp"] - c["start_timestamp"]) for c in unknown)

    task_rows = []
    retrieved, cited_report = set(), set()
    for task in tasks:
        sources = {s["id"]: s["url"] for s in task.get("sources") or []}
        suggestion = task.get("suggestion") or {}
        cited = {sources[i] for i in suggestion.get("source_ids", []) if i in sources}
        urls = set(sources.values())
        retrieved |= urls
        cited_report |= cited
        task_rows.append({
            "task_id": task.get("task_id"),
            "route": (task.get("routes") or [task.get("question", "")])[0],
            "status": task.get("status"),
            "source_type": task.get("source_type"),
            "retrieved_urls": sorted(urls),
            "cited_urls": sorted(cited),
        })

    review = research.get("review") or {}
    by_id = {task.get("task_id"): task for task in tasks}
    for task_id in (review.get("academic_task_ids") or []) + (review.get("feasibility_task_ids") or []):
        for source in (by_id.get(task_id) or {}).get("sources") or []:
            if source.get("url"):
                cited_report.add(source["url"])

    report_path = folder / "会后报告.md"
    title = report_path.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip() if report_path.is_file() else folder.name
    return {
        "folder": folder.name,
        "code": run_code(folder),
        "title": title,
        "duration_min": round(duration / 60, 2),
        "segments": len(chunks),
        "segments_per_min": round(len(chunks) / (duration / 60), 2),
        "speakers": len(speakers - {UNKNOWN_SPEAKER}),
        "unknown_segments": len(unknown),
        "unknown_seconds": round(unknown_seconds, 1),
        "tasks": len(tasks),
        "tasks_per_10min": round(len(tasks) / (duration / 600), 2),
        "statuses": dict(Counter(task.get("status") for task in tasks)),
        "task_rows": task_rows,
        "retrieved_urls": sorted(retrieved),
        "cited_urls": sorted(cited_report),
    }


def probe(url: str) -> dict:
    try:
        with requests.get(url, timeout=(5, 8), stream=True) as response:
            if 200 <= response.status_code < 300:
                outcome = "可访问"
            elif response.status_code in (404, 410):
                outcome = "已失效"
            else:
                outcome = "无法判定"
            return {"url": url, "status": response.status_code, "outcome": outcome}
    except requests.RequestException as error:
        return {"url": url, "status": type(error).__name__, "outcome": "无法判定"}


def style_axes(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(AXIS)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def footer(fig, text: str):
    fig.text(0.01, 0.012, text, fontsize=8, color=MUTED, gid="figure-footer")


def save(fig, path: Path, *, no_text: bool):
    if no_text:
        for ax in fig.axes:
            if ax.get_legend() is not None:
                ax.get_legend().remove()
            ax.tick_params(axis="both", which="both", labelbottom=False, labeltop=False,
                           labelleft=False, labelright=False)
        for label in fig.findobj(Text):
            label.set_visible(False)
    fig.savefig(path, dpi=180, bbox_inches="tight", facecolor=SURFACE)
    plt.close(fig)


def fig_tasks(runs: list[dict], path: Path, *, no_text: bool = False):
    statuses = [
        ("done", "有引用建议", GOOD, "#ffffff"),
        ("synthesis_failed", "有来源无建议", WARNING, INK),
        ("no_evidence", "无可用来源", SERIOUS, "#ffffff"),
        ("failed", "检索失败", CRITICAL, "#ffffff"),
        ("not_run", "未执行", AXIS, INK),
    ]
    order = sorted(runs, key=lambda r: r["duration_min"])
    fig, ax = plt.subplots(figsize=(10, 0.75 * len(order) + 2.6))
    for row, run in enumerate(order):
        counts = Counter(run["statuses"])
        left = 0
        for key, label, color, ink in statuses:
            count = counts.get(key, 0)
            if count:
                ax.barh(row, count, left=left, color=color, height=0.35,
                        edgecolor=SURFACE, linewidth=1.5, label=label if row == 0 else None)
                ax.text(left + count / 2, row, str(count), ha="center", va="center",
                        color=ink, fontsize=9)
                left += count
        annotation = f"{run['tasks']} · {run['tasks_per_10min']:.1f}/10min" if run["tasks"] else "0 · 弃答"
        ax.annotate(annotation, (left, row), xytext=(8, 0), textcoords="offset points",
                    va="center", fontsize=9, color=INK2)
    labels = [f"{run['code']} · {run['duration_min']:.1f} min" for run in order]
    ax.set_yticks(range(len(order)), labels)
    ax.invert_yaxis()
    ax.set_xlim(0, max([1] + [run["tasks"] for run in runs]) * 1.45)
    ax.set_xlabel("调研任务数")
    ax.set_title(f"图 1  每场会议的调研任务与结局（n={len(runs)} 场）", loc="left", fontsize=13)
    handle, label = ax.get_legend_handles_labels()
    if handle:
        ax.legend(handle, label, loc="upper center", bbox_to_anchor=(0.5, -0.22),
                  ncols=3, frameon=False, fontsize=9)
    style_axes(ax)
    footer(fig, "数据：private/cli/*/research.json；结局取任务 status")
    save(fig, path, no_text=no_text)


def fig_funnel(runs: list[dict], path: Path, *, no_text: bool = False):
    planned = sum(run["tasks"] for run in runs)
    rows = [task for run in runs for task in run["task_rows"]]
    searched = sum(1 for task in rows if task["status"] != "not_run")
    with_sources = sum(1 for task in rows if task["retrieved_urls"])
    cited = sum(1 for task in rows if task["cited_urls"])
    tiers = [("计划任务", planned), ("执行检索", searched), ("有可用来源", with_sources), ("进入任务建议", cited)]

    fig, ax = plt.subplots(figsize=(9, 4.4))
    if planned == 0:
        ax.text(0.5, 0.5, "本批运行没有调研任务\n（全部为弃答场次）", ha="center", va="center",
                fontsize=12, color=INK2, transform=ax.transAxes)
        ax.set_axis_off()
    else:
        for row, ((label, value), color) in enumerate(zip(tiers, ORDINAL)):
            ax.barh(row, value, color=color, height=0.5, edgecolor=SURFACE, linewidth=1.5)
            share = value / planned * 100
            ax.annotate(f"{value}（{share:.0f}%）", (value, row), xytext=(8, 0),
                        textcoords="offset points", va="center", fontsize=10, color=INK2)
        ax.set_yticks(range(len(tiers)), [label for label, _ in tiers])
        ax.invert_yaxis()
        ax.set_xlim(0, planned * 1.35)
        ax.set_xlabel("任务数")
        style_axes(ax)
    ax.set_title(f"图 3  检索漏斗：计划任务到可用证据（n={planned} 个任务）", loc="left", fontsize=13)
    footer(fig, "人工核验“引用支持结论”的比例需抽样标注，自动版未包含")
    save(fig, path, no_text=no_text)


def fig_sources(runs: list[dict], path: Path, *, no_text: bool = False):
    rows = [(run["code"], task) for run in runs for task in run["task_rows"]]
    fig, ax = plt.subplots(figsize=(10, 0.6 * len(rows) + 2.6))
    if not rows:
        ax.text(0.5, 0.5, "本批运行没有调研任务", ha="center", va="center",
                fontsize=12, color=INK2, transform=ax.transAxes)
        ax.set_axis_off()
    else:
        for row, (code, task) in enumerate(rows):
            total, cited = len(task["retrieved_urls"]), len(task["cited_urls"])
            ax.barh(row, cited, color=BLUE, height=0.35, edgecolor=SURFACE, linewidth=1.5,
                    label="被任务建议引用" if row == 0 else None)
            ax.barh(row, total - cited, left=cited, color=BLUE_LIGHT, height=0.35,
                    edgecolor=SURFACE, linewidth=1.5, label="检索返回但未引用" if row == 0 else None)
            ax.annotate(f"{cited}/{total}", (total, row), xytext=(8, 0), textcoords="offset points",
                        va="center", fontsize=9, color=INK2)
        ax.set_yticks(range(len(rows)), [f"{code} T{task['task_id']} · {task['route'][:14]}" for code, task in rows])
        ax.invert_yaxis()
        ax.set_xlim(0, max(len(task["retrieved_urls"]) for _, task in rows) * 1.3 + 1)
        ax.set_xlabel("去重 URL 数")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncols=2, frameon=False, fontsize=9)
        style_axes(ax)
    ax.set_title(f"图 4  每任务的检索来源与引用（n={len(rows)} 个任务）", loc="left", fontsize=13)
    footer(fig, "引用 = 任务建议 suggestion.source_ids 指向的来源")
    save(fig, path, no_text=no_text)


def fig_scaling(runs: list[dict], path: Path, *, no_text: bool = False):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), layout="constrained")
    specs = [("duration_min", "录音时长（分钟）"), ("segments_per_min", "转写密度（段/分钟）")]
    for ax, (key, xlabel) in zip(axes, specs):
        x_max = max(run[key] for run in runs)
        for run in runs:
            has_tasks = run["tasks"] > 0
            size = 30 + 8 * len(run["retrieved_urls"])
            ax.scatter(run[key], run["tasks"], s=size, color=BLUE if has_tasks else MUTED,
                       edgecolor=SURFACE, linewidth=2, zorder=3,
                       label=None)
            near_right = run[key] >= 0.8 * x_max
            offset, ha = ((-8, 6), "right") if near_right else ((6, 5), "left")
            ax.annotate(run["code"], (run[key], run["tasks"]), xytext=offset,
                        textcoords="offset points", ha=ha, fontsize=8, color=INK2)
        ax.set_xlabel(xlabel)
        ax.set_ylabel("调研任务数")
        ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(integer=True))
        style_axes(ax)
    handles = [
        plt.Line2D([], [], marker="o", linestyle="", markersize=8, color=BLUE, label="有调研任务"),
        plt.Line2D([], [], marker="o", linestyle="", markersize=8, color=MUTED, label="弃答（0 任务）"),
    ]
    axes[0].legend(handles=handles, loc="upper left", frameon=False, fontsize=9)
    fig.suptitle(f"图 5  会议规模、转写密度与产出（n={len(runs)} 场；气泡大小 = 来源数）",
                 x=0.01, ha="left", fontsize=13)
    footer(fig, "0 任务场次气泡固定最小尺寸")
    save(fig, path, no_text=no_text)


def fig_health(runs: list[dict], probes: list[dict], path: Path, *, no_text: bool = False):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), layout="constrained",
                             gridspec_kw={"width_ratios": [1, 1.25]})
    ax = axes[0]
    outcomes = [("可访问", GOOD), ("已失效", CRITICAL), ("无法判定", MUTED)]
    counts = Counter(row["outcome"] for row in probes)
    total = len(probes)
    if total:
        bars = ax.bar([label for label, _ in outcomes], [counts[label] for label, _ in outcomes],
                      color=[color for _, color in outcomes], width=0.55, edgecolor=SURFACE, linewidth=1.5)
        for bar, (label, _) in zip(bars, outcomes):
            value = counts[label]
            ax.annotate(f"{value}（{value / total * 100:.0f}%）", (bar.get_x() + bar.get_width() / 2, value),
                        xytext=(0, 4), textcoords="offset points", ha="center", fontsize=9, color=INK2)
        ax.set_ylim(0, max(1, max(counts.values())) * 1.3)
        ax.set_ylabel("URL 数")
        ax.set_title(f"引用链接可访问性（n={total}）", loc="left", fontsize=11)
    else:
        ax.text(0.5, 0.5, "没有可探测的引用链接", ha="center", va="center", fontsize=11,
                color=INK2, transform=ax.transAxes)
        ax.set_axis_off()
    style_axes(ax)

    ax = axes[1]
    retrieved = Counter(classify(url) for run in runs for url in run["retrieved_urls"])
    cited = Counter(classify(url) for run in runs for url in run["cited_urls"])
    types = [label for label, _ in TYPE_RULES] + ["其他"]
    if sum(retrieved.values()):
        rows = [("检索返回", retrieved), ("报告引用", cited)]
        for row, (name, counter) in enumerate(rows):
            left = 0.0
            row_total = sum(counter.values())
            for index, label in enumerate(types):
                share = counter[label] / row_total if row_total else 0
                if share:
                    ax.barh(row, share, left=left, color=SERIES[index], height=0.5,
                            edgecolor=SURFACE, linewidth=1.5,
                            label=label if row == 0 else None)
                    if share >= 0.08:
                        ax.text(left + share / 2, row, f"{share * 100:.0f}%", ha="center",
                                va="center", fontsize=8, color="#ffffff")
                    left += share
        ax.set_yticks(range(len(rows)), [name for name, _ in rows])
        ax.invert_yaxis()
        ax.set_xlim(0, 1)
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0], ["0", "25%", "50%", "75%", "100%"])
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncols=5, frameon=False, fontsize=8)
        ax.set_title("来源类型构成", loc="left", fontsize=11)
    else:
        ax.text(0.5, 0.5, "没有检索来源", ha="center", va="center", fontsize=11,
                color=INK2, transform=ax.transAxes)
        ax.set_axis_off()
    style_axes(ax)
    fig.suptitle("图 6  引用链接健康度与来源类型", x=0.01, ha="left", fontsize=13)
    footer(fig, "类型按域名规则粗分；可访问探测不校验内容是否支持结论")
    save(fig, path, no_text=no_text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="对已完成的 agent 运行目录生成自动评测指标与图 1/3/4/5/6。")
    parser.add_argument("runs", nargs="*", type=Path, help="运行目录；默认 private/cli/ami-*")
    parser.add_argument("--out", type=Path, help="输出目录，默认 private/eval/<时间戳>")
    parser.add_argument("--no-probe", action="store_true", help="跳过 HTTP 探测")
    parser.add_argument("--no-text", action="store_true", help="导出不含标题、图例、坐标标签和注释的图")
    args = parser.parse_args(argv)

    folders = args.runs or sorted((PROJECT_DIR / "private" / "cli").glob("ami-*"))
    if not folders:
        print("没有找到运行目录。请先运行 agent.py，或显式传入目录。")
        return 1
    runs = [run for folder in folders if (run := load_run(folder))]
    if not runs:
        print("没有可评测的运行。")
        return 1

    out = (args.out or PROJECT_DIR / "private" / "eval" / datetime.now().strftime("%Y%m%d-%H%M%S")).resolve()
    out.mkdir(parents=True, exist_ok=True)

    urls = sorted({url for run in runs for url in run["cited_urls"] if urlsplit(url).scheme in ("http", "https")})
    probes = []
    if urls and not args.no_probe:
        print(f"探测 {len(urls)} 个引用链接…", flush=True)
        with ThreadPoolExecutor(max_workers=8) as pool:
            probes = list(pool.map(probe, urls))

    metrics = {"generated_at": datetime.now().isoformat(timespec="seconds"), "runs": runs, "http_checks": probes}
    (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    fig_tasks(runs, out / "fig1_tasks.png", no_text=args.no_text)
    fig_funnel(runs, out / "fig3_funnel.png", no_text=args.no_text)
    fig_sources(runs, out / "fig4_sources.png", no_text=args.no_text)
    fig_scaling(runs, out / "fig5_scaling.png", no_text=args.no_text)
    fig_health(runs, probes, out / "fig6_url_health.png", no_text=args.no_text)

    print(f"评测目录：{out}")
    for run in runs:
        print(f"  {run['code']}: {run['duration_min']:.1f}min, {run['segments']} 段, "
              f"{run['speakers']} 人, {run['tasks']} 任务, {len(run['retrieved_urls'])} 来源, "
              f"{len(run['cited_urls'])} 引用")
    for name in ("fig1_tasks.png", "fig3_funnel.png", "fig4_sources.png", "fig5_scaling.png", "fig6_url_health.png"):
        print(f"  {out / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
