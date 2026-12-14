"""Score relation decisions against manual labels.

labels.csv schema: first_id,second_id,relation_or_none,labeler
  relation_or_none ∈ {refinement, objection, method_transfer, dependency, none}
  and represents the ground-truth relation in the first_id → second_id direction.

decisions.json schema (from judge.py):
  {"prompt_version": ..., "model": ..., "pairs": [
      {"first_id", "second_id", "edges": [
          {"source_id","target_id","relation","base_weight","reason"}]}]}

Scoring of precision/recall is direction-strict on the first_id → second_id
direction: the label is the single ground-truth relation for that direction, and
the model prediction is the first edge with source_id==first_id and
target_id==second_id (else "none"). Reverse-direction edges are not treated as
first→second predictions; they still count toward edge-production / total-edge /
per-relation-count statistics.
"""
import csv
import json
from collections import Counter
from pathlib import Path

RELATIONS = ["refinement", "objection", "method_transfer", "dependency"]
CLASSES = ["none"] + RELATIONS

OUT_DIR = Path(__file__).resolve().parent


def load_labels(path):
    labels = {}
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            key = (row["first_id"], row["second_id"])
            value = (row.get("relation_or_none") or "").strip() or "none"
            if value not in CLASSES:
                raise ValueError(f"invalid relation_or_none {value!r} for pair {key}")
            labels[key] = value
    return labels


def load_decisions(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    decisions = {
        (p["first_id"], p["second_id"]): p.get("edges", []) for p in data["pairs"]
    }
    return decisions, data


def pred_first_to_second(edges, first_id, second_id):
    for e in edges:
        if e.get("source_id") == first_id and e.get("target_id") == second_id:
            return e.get("relation")
    return "none"


def compute_metrics(labels, decisions):
    """Per-relation precision/recall and a 5x5 confusion matrix.

    labels: {(first_id, second_id): relation_or_none}
    decisions: {(first_id, second_id): [edge dicts]}
    """
    confusion = {gt: {pred: 0 for pred in CLASSES} for gt in CLASSES}
    per_relation = {r: {"tp": 0, "fp": 0, "fn": 0} for r in RELATIONS}

    for (first_id, second_id), gt in labels.items():
        edges = decisions.get((first_id, second_id), [])
        pred = pred_first_to_second(edges, first_id, second_id)
        if pred not in CLASSES:
            pred = "none"
        confusion[gt][pred] += 1
        for r in RELATIONS:
            if gt == r and pred == r:
                per_relation[r]["tp"] += 1
            if pred == r and gt != r:
                per_relation[r]["fp"] += 1
            if gt == r and pred != r:
                per_relation[r]["fn"] += 1

    metrics = {"n_labeled_pairs": len(labels), "per_relation": {}, "confusion": confusion}
    for r in RELATIONS:
        c = per_relation[r]
        precision = c["tp"] / (c["tp"] + c["fp"]) if (c["tp"] + c["fp"]) else None
        recall = c["tp"] / (c["tp"] + c["fn"]) if (c["tp"] + c["fn"]) else None
        metrics["per_relation"][r] = {
            "tp": c["tp"], "fp": c["fp"], "fn": c["fn"],
            "precision": precision, "recall": recall,
        }
    # miss: ground truth has an edge but the model predicted none (first→second).
    metrics["miss"] = sum(confusion[r]["none"] for r in RELATIONS)
    return metrics


def compute_production_stats(decisions):
    n_pairs = len(decisions)
    edges_lists = list(decisions.values())
    n_with_edge = sum(1 for e in edges_lists if e)
    total_edges = sum(len(e) for e in edges_lists)
    relation_counts = Counter(edge["relation"] for edges in edges_lists for edge in edges)
    return {
        "n_pairs": n_pairs,
        "n_pairs_with_edge": n_with_edge,
        "edge_production_rate": (n_with_edge / n_pairs) if n_pairs else None,
        "empty_judgment_rate": ((n_pairs - n_with_edge) / n_pairs) if n_pairs else None,
        "total_edges": total_edges,
        "relation_counts": dict(relation_counts),
    }


def main():
    labels_path = OUT_DIR / "labels.csv"
    decisions_path = OUT_DIR / "decisions.json"

    if not decisions_path.is_file():
        print("decisions.json not found; run judge.py first.")
        return

    decisions, meta = load_decisions(decisions_path)
    prod = compute_production_stats(decisions)
    print("=== 边产出统计（全部判定对，无需人工标注） ===")
    print(f"prompt_version: {meta.get('prompt_version')}")
    print(f"model: {meta.get('model')}")
    print(f"总对数: {prod['n_pairs']}")
    print(f"有边对数: {prod['n_pairs_with_edge']}")
    rate = prod["edge_production_rate"]
    print(f"边产出率: {'n/a' if rate is None else f'{rate:.4f}'}")
    erate = prod["empty_judgment_rate"]
    print(f"空判率: {'n/a' if erate is None else f'{erate:.4f}'}")
    print(f"总边数: {prod['total_edges']}")
    print(f"按 relation 计数: {prod['relation_counts']}")

    if not labels_path.is_file():
        print("\nlabels.csv 不存在：跳过 precision/recall/混淆矩阵（先按 labels.csv.example 标注）。")
        return

    labels = load_labels(labels_path)
    metrics = compute_metrics(labels, decisions)
    print("\n=== 关系级 precision/recall（方向严格：first_id → second_id） ===")
    print(f"标注对数: {metrics['n_labeled_pairs']}")
    for r in RELATIONS:
        m = metrics["per_relation"][r]
        p = "n/a" if m["precision"] is None else f"{m['precision']:.3f}"
        rec = "n/a" if m["recall"] is None else f"{m['recall']:.3f}"
        print(f"  {r:16s} tp={m['tp']} fp={m['fp']} fn={m['fn']} precision={p} recall={rec}")
    print(f"漏检（真值有边但模型判 none）: {metrics['miss']}")

    print("\n=== 混淆矩阵（行=真值, 列=预测） ===")
    print("真值\\预测".ljust(16) + "".join(c.ljust(12) for c in CLASSES))
    for gt in CLASSES:
        row = gt.ljust(16) + "".join(str(metrics["confusion"][gt][p]).ljust(12) for p in CLASSES)
        print(row)


if __name__ == "__main__":
    main()
