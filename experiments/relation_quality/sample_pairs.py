"""Generate all C(6,2)=15 undirected pairs for the relation-quality evaluation.

The runtime only holds 6 ready Idea Cards, so the original 100-pair stratified
sample is downgraded to the full set of 15 undirected pairs. Pairs are ordered by
meeting_id for deterministic output.
"""
import csv
import json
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
    ids = sorted(by_id)  # deterministic ordering by meeting_id
    pairs = [(a, b) for i, a in enumerate(ids) for b in ids[i + 1:]]

    rows = [
        {
            "first_id": first_id,
            "second_id": second_id,
            "first_idea": by_id[first_id]["idea"],
            "second_idea": by_id[second_id]["idea"],
        }
        for first_id, second_id in pairs
    ]

    with (OUT_DIR / "pairs.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["first_id", "second_id", "first_idea", "second_idea"])
        writer.writeheader()
        writer.writerows(rows)

    manifest = {
        "n_cards": len(cards),
        "n_pairs": len(pairs),
        "note": "因数据不足，100 对目标降级为全量 15 对",
        "sorted_by": "meeting_id",
        "card_meeting_ids": ids,
    }
    (OUT_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote pairs.csv with {len(pairs)} pairs; n_cards={len(cards)}")


if __name__ == "__main__":
    main()
