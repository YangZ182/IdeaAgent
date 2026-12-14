"""Run judge_pair over every sampled pair and write decisions.json.

Each of the 15 pairs triggers one real DeepSeek call. Per-pair failures are
printed and recorded with an empty edge list without aborting the remaining pairs.
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP_ROOT / "src"))
sys.path.insert(0, str(APP_ROOT / "experiments"))
from _eval_common import complete, load_cards, APP_ROOT, RUNTIME  # noqa: E402,F401
from ideaagent.idea_graph.relations import judge_pair, PROMPT_VERSION  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent


def main():
    cards = load_cards()
    by_id = {c["meeting_id"]: c for c in cards}

    pairs = []
    with (OUT_DIR / "pairs.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            pairs.append((row["first_id"], row["second_id"]))

    decisions = {"prompt_version": PROMPT_VERSION, "model": "deepseek-flash", "pairs": []}
    errors = []
    for i, (first_id, second_id) in enumerate(pairs, 1):
        first, second = by_id[first_id], by_id[second_id]
        try:
            edges = judge_pair(first, second, complete)
            errors_here = None
        except Exception as exc:  # noqa: BLE001
            edges = []
            errors_here = str(exc)
            errors.append((first_id, second_id, errors_here))
        decisions["pairs"].append(
            {"first_id": first_id, "second_id": second_id, "edges": edges}
        )
        if errors_here is None:
            print(f"[{i}/{len(pairs)}] {first_id[:8]} <-> {second_id[:8]}: {len(edges)} edge(s)")
        else:
            print(f"[{i}/{len(pairs)}] ERROR {first_id[:8]} <-> {second_id[:8]}: {errors_here}")

    (OUT_DIR / "decisions.json").write_text(
        json.dumps(decisions, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    total_pairs = len(decisions["pairs"])
    pairs_with_edges = sum(1 for p in decisions["pairs"] if p["edges"])
    total_edges = sum(len(p["edges"]) for p in decisions["pairs"])
    relation_counts = Counter(e["relation"] for p in decisions["pairs"] for e in p["edges"])

    print("\n=== Summary ===")
    print(f"总对数: {total_pairs}")
    print(f"有边对数: {pairs_with_edges}")
    print(f"总边数: {total_edges}")
    print(f"按 relation 计数: {dict(relation_counts)}")
    if pairs_with_edges == 0:
        print("!! 15 对全空：judge_pair 在真实卡片上仍无任何边产出（边产出率 = 0/15 = 0.0%）")

    if errors:
        print(f"\n{len(errors)} 对判边失败:")
        for fid, sid, msg in errors:
            print(f"  {fid} <-> {sid}: {msg}")


if __name__ == "__main__":
    main()
