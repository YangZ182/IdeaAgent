"""Per-meeting research-question breakdown (user / web / academic), no retrieval.

Generates the questions a meeting raises *from its transcript only*, by calling
``ideaagent.app.plan_research`` once per meeting (one LLM call, no web/academic
search). It then aggregates the ``source_type`` counts per meeting and renders a
stacked bar chart.

Transcript source
-----------------
The 20 AMI meetings are read from the official manual corpus
``.idea-agent/ami_manual_1.6.1.tar.gz`` (``words/{meeting}.{A|B|C|D}.words.xml``),
so no WhisperX transcription is needed. Word-level XML is merged by speaker and
time into the ``chunks`` shape that ``plan_research`` expects (the same shape
``app.load_transcript`` / ``transcribe`` produce).

Output layout (aligned with the existing eval batches)
------------------------------------------------------
    .idea-agent/eval-question-breakdown-YYYYMMDD-HHMMSS/
        manifest.json                      # meeting list + per-meeting counts
        question_metrics.json              # aggregate user/web/academic per meeting
        question_breakdown.png             # stacked bar chart (dpi=300)
        question_breakdown.pdf             # vector copy for Overleaf
        {meeting}/draft_plan.json          # full generated ResearchPlan (plan.tasks)

Run (after ensuring DEEPSEEK_API_KEY is set, same as idea_agent.py):
    .venv/Scripts/python experiments/question_breakdown/run_question_breakdown.py

Re-plot without spending tokens (reads existing draft_plan.json):
    .venv/Scripts/python experiments/question_breakdown/run_question_breakdown.py --plot-only
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tarfile
import time
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import requests

from ideaagent.app import plan_research, save_json  # noqa: E402
import ideaagent.app as _app  # noqa: E402


def _robust_deepseek(path, payload, attempts=6):
    """Network here goes through a flaky local proxy; retry with long timeouts."""
    last = None
    for attempt in range(attempts):
        try:
            response = requests.post(
                _app.API + path, json=payload, timeout=(60, 300),
                headers={"Authorization": f"Bearer {os.environ['DEEPSEEK_API_KEY']}"},
            )
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            last = exc
            time.sleep(min(2 ** attempt, 15))
    raise RuntimeError(f"DeepSeek unreachable after {attempts} attempts") from last


_app.deepseek = _robust_deepseek

DATA_DIR = ROOT / ".idea-agent"
AMI_MANUAL_TAR = DATA_DIR / "ami_manual_1.6.1.tar.gz"

# The 20 AMI meetings (mirrors data/datasets/*.m4a).
AMI_MEETINGS = [
    "ES2003a", "ES2004a", "ES2007a", "ES2008a", "ES2010a",
    "ES2011a", "ES2012a", "ES2013a", "ES2014a", "ES2015a",
    "IN1009", "IS1001a", "IS1003a", "IS1004a", "IS1005a",
    "IS1006a", "IS1007a", "IS1008a", "IS1009a", "TS3010a",
]

# AMI words are split per speaker file A/B/C/D; expose a stable label.
SPEAKER_ORDER = ["A", "B", "C", "D"]

# Stack order bottom -> top, and the only three source_type values allowed by the model.
CATEGORIES = ["user", "web", "academic"]
COLORS = {"user": "#4C72B0", "web": "#55A868", "academic": "#C44E52"}


def load_ami_words(meeting: str) -> list[dict]:
    """Read one meeting's manual word-level transcript from the AMI tarball.

    Returns a flat, time-sorted list of
    ``{"speaker","start","end","text","punc"}``; punctuation tokens carry
    ``punc=True`` and are joined to their preceding word in :func:`words_to_chunks`.
    """
    with tarfile.open(AMI_MANUAL_TAR) as tf:
        words: list[dict] = []
        for spk in SPEAKER_ORDER:
            name = f"words/{meeting}.{spk}.words.xml"
            try:
                member = tf.getmember(name)
            except KeyError:
                continue  # speaker absent from this meeting
            root = ET.fromstring(tf.extractfile(member).read())
            for el in root:
                if el.tag != "w":
                    continue  # skip <vocalsound/> and other non-word nodes
                start = float(el.attrib.get("starttime", 0.0))
                end = float(el.attrib.get("endtime", start))
                words.append({
                    "speaker": f"SPEAKER_{SPEAKER_ORDER.index(spk)}",
                    "start": start,
                    "end": end,
                    "text": el.text or "",
                    "punc": el.attrib.get("punc") == "true",
                })
    words.sort(key=lambda w: (w["start"], w["end"]))
    return words


def words_to_chunks(words: list[dict], gap_seconds: float = 1.0) -> list[dict]:
    """Merge flat words into speaker-turn chunks matching ``plan_research``'s input.

    A new chunk starts on a speaker change or a pause longer than ``gap_seconds``.
    Produces the same keys the pipeline builds in ``app.load_transcript``:
    ``chunk_index / speaker / start_timestamp / end_timestamp / duration_seconds /
    events / content``.
    """
    chunks: list[dict] = []
    current: dict | None = None
    for w in words:
        new_turn = (
            current is None
            or w["speaker"] != current["speaker"]
            or w["start"] - current["end_timestamp"] > gap_seconds
        )
        if new_turn:
            if current:
                chunks.append(current)
            current = {
                "chunk_index": len(chunks),
                "speaker": w["speaker"],
                "start_timestamp": w["start"],
                "end_timestamp": w["end"],
                "duration_seconds": w["end"] - w["start"],
                "events": [],
                "_pieces": [],  # temp: list of (text, is_punc)
            }
        if w["punc"]:
            if current["_pieces"]:
                prev_text, _ = current["_pieces"][-1]
                current["_pieces"][-1] = (prev_text + w["text"], True)
        else:
            current["_pieces"].append((w["text"], False))
        current["end_timestamp"] = w["end"]
        current["duration_seconds"] = current["end_timestamp"] - current["start_timestamp"]
    if current:
        chunks.append(current)

    out: list[dict] = []
    for ch in chunks:
        ch["content"] = " ".join(t for t, _ in ch["_pieces"]).strip()
        ch.pop("_pieces", None)
        if ch["content"]:
            out.append(ch)
    return out


def load_or_generate(meeting: str, meeting_dir: Path, allow_user_questions: bool) -> dict:
    """Return the ResearchPlan dump for one meeting, reusing an existing file when present."""
    plan_path = meeting_dir / "draft_plan.json"
    if plan_path.is_file():
        return json.loads(plan_path.read_text(encoding="utf-8"))

    chunks = words_to_chunks(load_ami_words(meeting))
    if not chunks:
        raise RuntimeError(f"{meeting}: no usable words in AMI transcript")
    plan = plan_research(chunks, allow_user_questions=allow_user_questions)
    plan_data = plan.model_dump()
    meeting_dir.mkdir(parents=True, exist_ok=True)
    save_json(plan_path, plan_data)
    return plan_data


def aggregate(plans: dict[str, dict]) -> dict:
    """Per-meeting user/web/academic counts plus total, keyed by meeting name."""
    metrics: dict[str, dict] = {}
    for meeting, plan in plans.items():
        counter = Counter(
            t.get("source_type") for t in plan.get("tasks", [])
        )
        row = {cat: counter.get(cat, 0) for cat in CATEGORIES}
        row["total"] = sum(row.values())
        metrics[meeting] = row
    return metrics


def plot_breakdown(metrics: dict, out_png: Path, out_pdf: Path) -> None:
    meetings = list(metrics)
    x = range(len(meetings))
    fig, ax = plt.subplots(figsize=(max(8, 0.5 * len(meetings)), 5.5))
    bottoms = [0.0] * len(meetings)
    for cat in CATEGORIES:
        values = [metrics[m][cat] for m in meetings]
        ax.bar(x, values, bottom=bottoms, color=COLORS[cat], label=cat, width=0.7)
        for i, v in enumerate(values):
            if v > 0:
                ax.text(i, bottoms[i] + v / 2, str(v), ha="center", va="center",
                        fontsize=8, color="white", fontweight="bold")
        bottoms = [b + v for b, v in zip(bottoms, values)]
    for i, m in enumerate(meetings):
        ax.text(i, bottoms[i] + 0.15, str(metrics[m]["total"]), ha="center",
                va="bottom", fontsize=9, fontweight="bold")
    ax.set_xticks(list(x), meetings, rotation=45, ha="right")
    ax.set_ylabel("questions")
    ax.set_title("Research questions per meeting (user / web / academic)")
    ax.legend(ncol=len(CATEGORIES), loc="upper right")
    ax.set_ylim(0, max(bottoms) * 1.15 if bottoms else 1)
    fig.tight_layout()
    fig.savefig(out_png, dpi=300)
    fig.savefig(out_pdf)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meetings", nargs="*", default=AMI_MEETINGS,
                        help="meeting ids to process (default: all 20 AMI meetings)")
    parser.add_argument("--output-dir", default=None,
                        help="override output dir (default: .idea-agent/eval-question-breakdown-<ts>)")
    parser.add_argument("--no-user", action="store_true",
                        help="pass allow_user_questions=False (user segment becomes 0)")
    parser.add_argument("--plot-only", action="store_true",
                        help="only re-plot from existing draft_plan.json, no LLM calls")
    parser.add_argument("--gap-seconds", type=float, default=1.0,
                        help="pause length that splits a chunk (default 1.0s)")
    args = parser.parse_args()

    output_dir = Path(args.output_dir) if args.output_dir else (
        DATA_DIR / f"eval-question-breakdown-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    plans: dict[str, dict] = {}
    for meeting in args.meetings:
        meeting_dir = output_dir / meeting
        if args.plot_only:
            plan_path = meeting_dir / "draft_plan.json"
            if not plan_path.is_file():
                raise FileNotFoundError(f"{plan_path} missing (run without --plot-only first)")
            plans[meeting] = json.loads(plan_path.read_text(encoding="utf-8"))
        else:
            plans[meeting] = load_or_generate(
                meeting, meeting_dir, allow_user_questions=not args.no_user,
            )

    metrics = aggregate(plans)
    save_json(output_dir / "question_metrics.json", {
        "categories": CATEGORIES,
        "allow_user_questions": not args.no_user,
        "meetings": metrics,
    })
    save_json(output_dir / "manifest.json", {
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "ami_manual_1.6.1.tar.gz",
        "meetings": {m: metrics[m] for m in args.meetings},
    })
    plot_breakdown(metrics, output_dir / "question_breakdown.png",
                   output_dir / "question_breakdown.pdf")
    print(f"wrote {output_dir}")
    for m in args.meetings:
        print(f"  {m:10s} {metrics[m]}")


if __name__ == "__main__":
    main()
