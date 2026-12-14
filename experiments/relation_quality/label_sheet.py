"""Generate label_sheet.md for manual annotation.

The sheet lists, per pair, the two cards' idea and created_at only; system edge
predictions are intentionally omitted so annotators stay unblinded to the model.
"""
import csv
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP_ROOT / "src"))
sys.path.insert(0, str(APP_ROOT / "experiments"))
from _eval_common import load_cards, APP_ROOT, RUNTIME  # noqa: E402,F401

OUT_DIR = Path(__file__).resolve().parent


def main():
    cards = load_cards()
    by_id = {c["meeting_id"]: c for c in cards}

    pairs = []
    with (OUT_DIR / "pairs.csv").open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            pairs.append((row["first_id"], row["second_id"]))

    lines = [
        "# Idea Relation 人工标注表",
        "",
        f"- n_cards = {len(cards)}",
        f"- n_pairs = {len(pairs)}",
        "- 每对标注 `relation_or_none`，表示 **first_id → second_id 方向** 的真值关系。",
        "- relation_or_none ∈ {refinement, objection, method_transfer, dependency, none}。",
        "- 本表不显示系统判边结果，请独立判断后回填 labels.csv。",
        "",
    ]
    for i, (first_id, second_id) in enumerate(pairs, 1):
        fcard, scard = by_id[first_id], by_id[second_id]
        lines += [
            f"## Pair {i}",
            "",
            f"- first_id: `{first_id}`  (created_at: {fcard['created_at']})",
            f"- second_id: `{second_id}`  (created_at: {scard['created_at']})",
            "",
            "**first idea:**",
            "",
            f"> {fcard['idea']}",
            "",
            "**second idea:**",
            "",
            f"> {scard['idea']}",
            "",
        ]
    (OUT_DIR / "label_sheet.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote label_sheet.md with {len(pairs)} pairs")


if __name__ == "__main__":
    main()
