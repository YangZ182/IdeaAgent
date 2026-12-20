"""Select thresholds on frozen development identities, then evaluate held-out identities."""

import csv
import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree
import zipfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[3]
RUN = Path(__file__).resolve().parent / "artifacts" / "all-current-20261127"
T_VALUES = np.round(np.arange(-1, 1.0001, 0.005), 3)
M_VALUES = np.round(np.arange(0, 2.0001, 0.01), 2)


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def unit(vector):
    values = np.asarray(vector, dtype=float)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
        return None
    norm = np.linalg.norm(values)
    return values / norm if norm > 0 else None


def write_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def annotations(archive, meeting_lookup, code):
    result = {}
    meeting = meeting_lookup[code]
    for speaker in meeting:
        if speaker.tag != "speaker":
            continue
        name = f"words/{code}.{speaker.get('nxt_agent')}.words.xml"
        intervals = []
        for word in ElementTree.fromstring(archive.read(name)):
            if word.get("starttime") is not None and word.get("endtime") is not None:
                start, end = float(word.get("starttime")), float(word.get("endtime"))
                if end > start:
                    intervals.append((start, end))
        merged = []
        for start, end in sorted(intervals):
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], end)
            else:
                merged.append([start, end])
        result[speaker.get("global_name")] = np.array(merged, dtype=float).reshape(-1, 2)
    return result


def map_clusters(record, truth):
    offset = record["offset_seconds"]
    by_label = defaultdict(list)
    for segment in record["segments"]:
        by_label[segment["speaker"]].append((segment["start"] + offset, segment["end"] + offset))
    rows = []
    for label, embedding in record["speaker_embeddings"].items():
        vector = unit(embedding)
        overlaps = {}
        for person, intervals in truth.items():
            total = 0.0
            for start, end in by_label[label]:
                total += np.maximum(0, np.minimum(end, intervals[:, 1]) - np.maximum(start, intervals[:, 0])).sum()
            overlaps[person] = float(total)
        total = sum(overlaps.values())
        person = max(overlaps, key=overlaps.get) if total >= 2 else None
        purity = overlaps[person] / total if person and total else 0.0
        rows.append({"code": record["recording_code"], "part": record["part"], "label": label,
                     "person": person, "purity": purity, "word_overlap_seconds": total,
                     "mixed": bool(person and purity < 0.8), "valid_vector": vector is not None,
                     "vector": vector})
    return rows


def rank_probes(rows, gallery, known_people):
    ranked, pairs = [], []
    names = sorted(gallery)
    references = np.stack([gallery[name]["vector"] for name in names])
    for row in rows:
        if row["vector"] is None:
            ranked.append({**{key: value for key, value in row.items() if key != "vector"},
                           "known": row["person"] in known_people if row["person"] else None,
                           "best_person": None, "s1": None, "margin": None})
            continue
        scores = references @ row["vector"]
        order = np.argsort(-scores, kind="stable")
        ranked.append({**{key: value for key, value in row.items() if key != "vector"},
                       "known": row["person"] in known_people if row["person"] else None,
                       "best_person": names[order[0]], "s1": float(scores[order[0]]),
                       "margin": float(scores[order[0]] - scores[order[1]]) if len(names) > 1 else None})
        if row["person"]:
            for name, score in zip(names, scores):
                pairs.append({"code": row["code"], "label": row["label"], "person": row["person"],
                              "reference_person": name, "same": name == row["person"], "score": float(score)})
    return ranked, pairs


def usable(rows):
    return [row for row in rows if row["person"] and row["s1"] is not None and row["margin"] is not None]


def metrics(rows, threshold, margin, resolve_conflicts=False):
    data = usable(rows)
    known = [row for row in data if row["known"]]
    unknown = [row for row in data if not row["known"]]
    passed = lambda row: row["s1"] >= threshold and row["margin"] >= margin
    collisions = Counter((row["code"], row["best_person"]) for row in data if passed(row))
    accepted = lambda row: passed(row) and (not resolve_conflicts or collisions[(row["code"], row["best_person"])] == 1)
    correct = sum(accepted(row) and row["best_person"] == row["person"] for row in known)
    wrong = sum(accepted(row) and row["best_person"] != row["person"] for row in known)
    false = sum(accepted(row) for row in unknown)
    mixed = [row for row in data if row["mixed"]]
    return {"scorable_clusters": len(data), "known_probes": len(known), "unknown_probes": len(unknown),
            "known_correct": correct, "known_wrong": wrong, "known_rejected": len(known) - correct - wrong,
            "unknown_false_identifications": false,
            "correct_rate": correct / len(known) if known else None,
            "wrong_id_rate": wrong / len(known) if known else None,
            "fpir": false / len(unknown) if unknown else None,
            "unscorable_clusters": len(rows) - len(data), "mixed_clusters": len(mixed),
            "accepted_mixed_clusters": sum(accepted(row) for row in mixed),
            "conflict_rejected_clusters": sum(passed(row) and collisions[(row["code"], row["best_person"])] > 1 for row in data) if resolve_conflicts else 0,
            "unique_known_people": len({row["person"] for row in known}),
            "unique_unknown_people": len({row["person"] for row in unknown}),
            "recordings": len({row["code"] for row in rows})}


def select_threshold(rows):
    data = usable(rows)
    known = np.array([bool(row["known"]) for row in data])
    correct_id = np.array([row["best_person"] == row["person"] for row in data])
    scores = np.array([row["s1"] for row in data])
    margins = np.array([row["margin"] for row in data])
    n_known, n_unknown = known.sum(), (~known).sum()
    if not n_known or not n_unknown:
        raise RuntimeError("Both known and unknown development probes are required.")
    heat = np.full((len(M_VALUES), len(T_VALUES)), np.nan)
    best = None
    grid = []
    for index, threshold in enumerate(T_VALUES):
        accept = (scores[:, None] >= threshold) & (margins[:, None] >= M_VALUES)
        correct = (accept & (known & correct_id)[:, None]).sum(axis=0)
        wrong = (accept & (known & ~correct_id)[:, None]).sum(axis=0)
        false = (accept & (~known)[:, None]).sum(axis=0)
        feasible = (wrong / n_known <= 0.01) & (false / n_unknown <= 0.01) & (correct > 0)
        heat[feasible, index] = correct[feasible] / n_known
        for margin_index in np.flatnonzero(feasible):
            margin = M_VALUES[margin_index]
            key = (int(correct[margin_index]), -int(wrong[margin_index]), float(threshold), float(margin))
            grid.append({"t": float(threshold), "m": float(margin), "correct": int(correct[margin_index]),
                         "wrong": int(wrong[margin_index]), "false": int(false[margin_index])})
            if best is None or key > best[0]:
                best = (key, float(threshold), float(margin))
    if best is None:
        return None, heat, grid
    return {"t": best[1], "m": best[2], "selection_partition": "development",
            "rule": "FPIR<=1%, known wrong-ID<=1%; maximize correct count; tie lower wrong count, then higher t, then higher m"}, heat, grid


def bootstrap(rows, threshold, margin, repetitions=2000):
    groups = sorted({row["code"] for row in rows})
    rng = np.random.default_rng(20261127)
    values = {key: [] for key in ("correct_rate", "wrong_id_rate", "fpir")}
    grouped = {group: [row for row in rows if row["code"] == group] for group in groups}
    for _ in range(repetitions):
        sample = [row for group in rng.choice(groups, size=len(groups), replace=True) for row in grouped[group]]
        result = metrics(sample, threshold, margin)
        for key in values:
            if result[key] is not None:
                values[key].append(result[key])
    return {"unit": "recording cluster; all probes kept together", "groups": len(groups), "repetitions": repetitions,
            "percentile_95": {key: [float(x) for x in np.quantile(value, [0.025, 0.975])] for key, value in values.items()},
            "warning": "Zero-error bootstrap intervals may degenerate to [0,0]; this is not evidence of zero population error. Only ten recording clusters per partition."}


def main():
    global RUN
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, default=RUN)
    args = parser.parse_args()
    RUN = args.run_dir.resolve()
    manifest_path = RUN / "evaluation_manifest.json"
    manifest = load_json(manifest_path)
    records = {}
    for path in sorted((RUN / "extractions").rglob("*.json")):
        record = load_json(path)
        if "speaker_embeddings" in record and "part" in record:
            records[(record["recording_code"], record["part"])] = record
    missing = [(entry["code"], part) for entry in manifest["records"] for part in ("full", "enroll", "probe")
               if (entry["code"], part) not in records]
    if missing:
        raise RuntimeError(f"Incomplete extraction; no final analysis: {missing}")
    for entry in manifest["records"]:
        digest = hashlib.sha256(Path(entry["path"]).read_bytes()).hexdigest()
        if digest != entry["source_sha256"]:
            raise RuntimeError(f"Input changed since frozen split: {entry['code']}")
        first, second = records[(entry["code"], "enroll")], records[(entry["code"], "probe")]
        if first["offset_seconds"] + first["duration_seconds"] > second["offset_seconds"]:
            raise RuntimeError("Enrollment and probe audio overlap.")

    mapped = {}
    with zipfile.ZipFile(ROOT / ".idea-agent" / "speaker-qa" / "annotations.zip") as archive:
        lookup = {meeting.get("observation"): meeting for meeting in ElementTree.fromstring(
            archive.read("corpusResources/meetings.xml"))}
        for (code, part), record in records.items():
            mapped[(code, part)] = map_clusters(record, annotations(archive, lookup, code))
    output = RUN / "analysis"
    output.mkdir(exist_ok=True)
    partition_results, partition_pairs, gallery_rows = {}, {}, []
    coverage = []
    for partition in ("development", "test"):
        entries = [entry for entry in manifest["records"] if entry["partition"] == partition]
        known = {person for entry in entries for person in entry["known_people"]}
        gallery = {}
        for entry in entries:
            for person in entry["known_people"]:
                candidates = [row for row in mapped[(entry["code"], "enroll")]
                              if row["person"] == person and row["vector"] is not None and row["purity"] >= 0.8]
                if candidates:
                    gallery[person] = max(candidates, key=lambda row: row["word_overlap_seconds"])
            for part in ("enroll", "probe"):
                rows = mapped[(entry["code"], part)]
                coverage.append({"partition": partition, "code": entry["code"], "part": part,
                                 "clusters": len(rows), "valid_vectors": sum(row["valid_vector"] for row in rows),
                                 "mapped_clusters": sum(bool(row["person"]) for row in rows),
                                 "mixed_clusters": sum(row["mixed"] for row in rows),
                                 "expected_people": len(entry["all_people"]),
                                 "represented_people": len({row["person"] for row in rows if row["person"]})})
        if len(gallery) < 2:
            raise RuntimeError(f"Insufficient gallery: {partition}")
        for person, row in gallery.items():
            gallery_rows.append({"partition": partition, "person": person, "code": row["code"],
                                 "label": row["label"], "purity": row["purity"], "speech_seconds": row["word_overlap_seconds"]})
        probes = [row for entry in entries for row in mapped[(entry["code"], "probe")]]
        ranked, pairs = rank_probes(probes, gallery, known)
        partition_results[partition] = ranked
        partition_pairs[partition] = pairs
    selected, heat, grid = select_threshold(partition_results["development"])
    frozen_path = output / "frozen_threshold.json"
    frozen_choice = {"evaluation_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(), "selection": selected}
    if frozen_path.exists() and load_json(frozen_path) != frozen_choice:
        raise RuntimeError("Selected threshold differs from frozen choice; do not retune after viewing test data.")
    frozen_path.write_text(json.dumps(frozen_choice, indent=2), encoding="utf-8")
    write_csv(output / "feasible_development_grid.csv", grid)
    write_csv(output / "coverage.csv", coverage)
    write_csv(output / "gallery.csv", gallery_rows)
    write_csv(output / "probes.csv", [{"partition": partition, **row} for partition, rows in partition_results.items() for row in rows])
    write_csv(output / "pairs.csv", [{"partition": partition, **row} for partition, rows in partition_pairs.items() for row in rows])
    summary = {"manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
               "extraction_method": manifest.get("method", "Automatic diarization and clustering"),
               "primary_task": "same-recording non-overlapping halves, distinct development/test identities",
               "files": len(manifest["records"]), "unique_annotated_people": 80,
               "gallery_counts": dict(Counter(row["partition"] for row in gallery_rows)),
               "selection": selected, "baseline": {}, "selected_metrics": {}, "bootstrap": {}, "runtime_conflict_metrics": {},
               "production_threshold_changed": False,
               "limitations": ["Primary positive comparisons are same-session, not cross-session.",
                               "If oracle-labelled extraction is used, these thresholds do not validate automatic diarization/clustering; source of speaker identity is manual AMI metadata.",
                               "Cluster truth uses dominant manual AMI timed-word overlap; mixed clusters are disclosed, not clean isolated speakers.",
                               "No oracle purity filter is available at runtime; enrollment purity filtering represents manually confirmed references.",
                               "Pair counts are correlated and not independent speaker trials.",
                               "Twenty unknown identities per partition cannot establish a 1% population FPIR guarantee."]}
    for partition, rows in partition_results.items():
        summary["baseline"][partition] = metrics(rows, 0.5, 0.1)
        if selected:
            summary["selected_metrics"][partition] = metrics(rows, selected["t"], selected["m"])
            summary["bootstrap"][partition] = bootstrap(rows, selected["t"], selected["m"])
            summary["runtime_conflict_metrics"][partition] = {
                "baseline": metrics(rows, 0.5, 0.1, resolve_conflicts=True),
                "selected": metrics(rows, selected["t"], selected["m"], resolve_conflicts=True)}
    if selected:
        supplemental = []
        dev_gallery = {row["person"]: next(value for value in mapped[(row["code"], "enroll")] if value["label"] == row["label"])
                       for row in gallery_rows if row["partition"] == "development"}
        dev_known = {person for entry in manifest["records"] if entry["partition"] == "development" for person in entry["known_people"]}
        for code in ("ES2003b", "ES2003c"):
            if (code, "full") in mapped:
                ranked, _ = rank_probes(mapped[(code, "full")], dev_gallery, dev_known)
                supplemental.extend(ranked)
        summary["supplemental_cross_session"] = metrics(supplemental, selected["t"], selected["m"]) if supplemental else None
        write_csv(output / "supplemental_cross_session_probes.csv", supplemental)
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    fig, axes = plt.subplots(2, 2, figsize=(13, 9), layout="constrained")
    colors = {True: "#17685c", False: "#bc5344"}
    for same in (True, False):
        values = [row["score"] for row in partition_pairs["development"] if row["same"] == same]
        axes[0, 0].hist(values, bins=np.linspace(-0.3, 1, 40), density=True, alpha=0.55,
                        color=colors[same], label=f"{'Same' if same else 'Different'} identity pairs (n={len(values)})")
    axes[0, 0].axvline(0.5, color="gray", linestyle="--", label="Old t=0.5")
    if selected:
        axes[0, 0].axvline(selected["t"], color="#315b95", label=f"Selected t={selected['t']:.3f}")
    axes[0, 0].set(title="A  Development pair distributions (correlated)", xlabel="Cosine similarity", ylabel="Density")
    axes[0, 0].legend(fontsize=8)
    for partition, style in (("development", "-"), ("test", "--")):
        pairs = partition_pairs[partition]
        same = np.array([row["score"] for row in pairs if row["same"]])
        other = np.array([row["score"] for row in pairs if not row["same"]])
        fpr = [np.mean(other >= threshold) for threshold in T_VALUES]
        tpr = [np.mean(same >= threshold) for threshold in T_VALUES]
        axes[0, 1].plot(fpr, tpr, style, label=partition)
    axes[0, 1].set(title="B  Pair ROC (auxiliary, not gallery FPIR)", xlabel="Pair false-match rate", ylabel="Pair true-match rate", xlim=(0, 1), ylim=(0, 1.02))
    axes[0, 1].legend()
    margin_limit = min(2, max(0.6, selected["m"] + 0.05 if selected else 0.6))
    crop = M_VALUES <= margin_limit
    plot = axes[1, 0].imshow(heat[crop], origin="lower", aspect="auto", extent=[-1, 1, 0, float(M_VALUES[crop][-1])],
                            vmin=0, vmax=1, cmap="viridis")
    if selected:
        axes[1, 0].scatter(selected["t"], selected["m"], marker="*", color="red", s=130, label=f"t={selected['t']:.3f}, m={selected['m']:.2f}")
        axes[1, 0].legend(fontsize=8)
    axes[1, 0].set(title="C  Development correct rate under both 1% constraints", xlabel="Threshold t", ylabel="Top-2 margin m", xlim=(0, 1))
    fig.colorbar(plot, ax=axes[1, 0], label="Known correct automatic rate")
    labels, values = [], {"correct_rate": [], "wrong_id_rate": [], "fpir": []}
    for partition in ("development", "test"):
        for condition in ("baseline", "selected_metrics"):
            result = summary[condition].get(partition)
            if result:
                labels.append(f"{partition}\n{'old' if condition == 'baseline' else 'selected'}")
                for key in values:
                    values[key].append(result[key] or 0)
    x = np.arange(len(labels))
    for index, (key, data) in enumerate(values.items()):
        axes[1, 1].bar(x + (index - 1) * 0.24, np.array(data) * 100, 0.24, label=key)
    axes[1, 1].set_xticks(x, labels, fontsize=8)
    axes[1, 1].set(title="D  Gallery decisions: frozen test evaluated once", ylabel="Percent", ylim=(0, 105))
    axes[1, 1].legend(fontsize=8)
    for ax in axes.flat:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(alpha=0.15)
    method_label = "Manual-label embedding pilot" if manifest.get("method") else "Automatic diarization pilot"
    fig.suptitle(f"{method_label}: disjoint recording halves; no automatic-clustering or cross-session guarantee", fontsize=12)
    fig.savefig(output / "threshold_results.png", dpi=180, bbox_inches="tight")
    fig.savefig(output / "threshold_results.svg", bbox_inches="tight")
    plt.close(fig)
    print(json.dumps({"selection": selected, "metrics": summary["selected_metrics"], "output": str(output)}, ensure_ascii=True))


if __name__ == "__main__":
    main()
