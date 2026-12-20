"""Score step 1: within-meeting speaker classification.

For each meeting, compare the annotation-assisted probe (second half) embedding of
each speaker against the enroll (first half) embeddings of every speaker:
- closed-set top-1 classification accuracy (headline "归类比例");
- same/different cosine pairs at the fixed 0.5 threshold (TPR / FPR);
- a pooled 4x4 confusion matrix over the standard A/B/C/D four-speaker meetings.
"""

import csv
import json
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent
EXTRACTIONS = BASE / "artifacts" / "run-20261208" / "extractions"
RESULTS = BASE / "results"
THRESHOLD = 0.5


def unit(vector):
    values = np.asarray(vector, dtype=float)
    if values.ndim != 1 or values.size == 0 or not np.isfinite(values).all():
        return None
    norm = np.linalg.norm(values)
    return (values / norm).tolist() if norm > 0 else None


def cosine(u, v):
    return float(np.dot(np.asarray(u, dtype=float), np.asarray(v, dtype=float)))


def write_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def main():
    RESULTS.mkdir(parents=True, exist_ok=True)
    attribution, pairs, decisions = [], [], []
    std_meetings = []
    totals = {"meetings": 0, "scorable": 0, "correct": 0,
              "same": 0, "same_accepted": 0, "diff": 0, "diff_accepted": 0}
    for code_dir in sorted(EXTRACTIONS.iterdir()):
        enroll_path = code_dir / "enroll.json"
        probe_path = code_dir / "probe.json"
        if not enroll_path.exists() or not probe_path.exists():
            continue
        code = code_dir.name
        enroll = json.loads(enroll_path.read_text(encoding="utf-8"))
        probe = json.loads(probe_path.read_text(encoding="utf-8"))
        e_raw = enroll.get("speaker_embeddings") or {}
        p_raw = probe.get("speaker_embeddings") or {}
        agents = sorted(set(e_raw) & set(p_raw))
        ev = {a: unit(e_raw.get(a)) for a in agents}
        pv = {a: unit(p_raw.get(a)) for a in agents}
        scorable = [a for a in agents if ev[a] is not None and pv[a] is not None]
        n_official = len(agents)
        n_scorable = len(scorable)
        if n_scorable == 0:
            attribution.append({"meeting": code, "n_official_speakers": n_official, "n_scorable": 0,
                                "top1_correct": 0, "top1_accuracy": None, "chance": None,
                                "same_recall_05": None, "diff_far_05": None,
                                "pairwise_accuracy_05": None, "n_same": 0, "n_diff": 0})
            continue
        if set(scorable) == {"A", "B", "C", "D"}:
            std_meetings.append(code)
        correct = 0
        for probe_agent in scorable:
            scores = [cosine(ev[enroll_agent], pv[probe_agent]) for enroll_agent in scorable]
            predicted = scorable[int(np.argmax(scores))]
            if predicted == probe_agent:
                correct += 1
            decisions.append({"meeting": code, "true": probe_agent, "predicted": predicted,
                              "correct": predicted == probe_agent})
            for enroll_agent, score in zip(scorable, scores):
                pairs.append({"meeting": code, "enroll_agent": enroll_agent, "probe_agent": probe_agent,
                              "same": enroll_agent == probe_agent, "score": score})
        same_rows = [r for r in pairs if r["meeting"] == code and r["same"]]
        diff_rows = [r for r in pairs if r["meeting"] == code and not r["same"]]
        n_same = len(same_rows)
        n_diff = len(diff_rows)
        same_accepted = sum(r["score"] >= THRESHOLD for r in same_rows)
        diff_accepted = sum(r["score"] >= THRESHOLD for r in diff_rows)
        pairwise_accuracy = (same_accepted + (n_diff - diff_accepted)) / (n_same + n_diff) if (n_same + n_diff) else None
        attribution.append({
            "meeting": code, "n_official_speakers": n_official, "n_scorable": n_scorable,
            "top1_correct": correct, "top1_accuracy": correct / n_scorable,
            "chance": 1 / n_scorable, "n_same": n_same, "n_diff": n_diff,
            "same_recall_05": same_accepted / n_same if n_same else None,
            "diff_far_05": diff_accepted / n_diff if n_diff else None,
            "pairwise_accuracy_05": pairwise_accuracy})
        totals["meetings"] += 1
        totals["scorable"] += n_scorable
        totals["correct"] += correct
        totals["same"] += n_same
        totals["same_accepted"] += same_accepted
        totals["diff"] += n_diff
        totals["diff_accepted"] += diff_accepted

    pooled = {
        "meeting": "POOLED", "n_official_speakers": None, "n_scorable": totals["scorable"],
        "top1_correct": totals["correct"],
        "top1_accuracy": totals["correct"] / totals["scorable"] if totals["scorable"] else None,
        "chance": None, "n_same": totals["same"], "n_diff": totals["diff"],
        "same_recall_05": totals["same_accepted"] / totals["same"] if totals["same"] else None,
        "diff_far_05": totals["diff_accepted"] / totals["diff"] if totals["diff"] else None,
        "pairwise_accuracy_05": (totals["same_accepted"] + (totals["diff"] - totals["diff_accepted"]))
                                / (totals["same"] + totals["diff"]) if (totals["same"] + totals["diff"]) else None,
    }
    attribution.append(pooled)
    write_csv(RESULTS / "attribution.csv", attribution)
    write_csv(RESULTS / "pairs.csv", pairs)
    write_csv(RESULTS / "decisions.csv", decisions)

    labels = ["A", "B", "C", "D"]
    matrix = np.zeros((4, 4), dtype=int)
    for r in decisions:
        if r["meeting"] in std_meetings:
            matrix[labels.index(r["true"]), labels.index(r["predicted"])] += 1
    confusion_matrix = [{"true": t, "predicted": p, "count": int(matrix[i, j])}
                        for i, t in enumerate(labels) for j, p in enumerate(labels)]
    write_csv(RESULTS / "confusion_matrix.csv", confusion_matrix)

    same_scores = sorted(r["score"] for r in pairs if r["same"])
    diff_scores = sorted(r["score"] for r in pairs if not r["same"])
    summary = {
        "threshold": THRESHOLD, "meetings_scored": totals["meetings"],
        "standard_four_speaker_meetings": std_meetings,
        "top1": {"correct": totals["correct"], "scorable": totals["scorable"],
                 "accuracy": pooled["top1_accuracy"]},
        "fixed_05": {"same_pairs": totals["same"], "same_accepted": totals["same_accepted"],
                     "same_recall": pooled["same_recall_05"],
                     "diff_pairs": totals["diff"], "diff_accepted": totals["diff_accepted"],
                     "diff_far": pooled["diff_far_05"],
                     "pairwise_accuracy": pooled["pairwise_accuracy_05"]},
        "score_distribution": {"same_n": len(same_scores), "diff_n": len(diff_scores),
                               "same_min": same_scores[0] if same_scores else None,
                               "same_max": same_scores[-1] if same_scores else None,
                               "diff_min": diff_scores[0] if diff_scores else None,
                               "diff_max": diff_scores[-1] if diff_scores else None},
    }
    (RESULTS / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
