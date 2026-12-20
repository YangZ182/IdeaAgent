"""Score independently diarized AMI excerpts in the existing project environment.

Reference speech is the union of positive-duration AMI ``w`` word intervals.
Manual labels are used only for scoring, never for extraction or clustering.
"""

from collections import Counter, defaultdict
import csv
import hashlib
import importlib.metadata
import json
from pathlib import Path
import zipfile
from xml.etree import ElementTree

import numpy as np
from pyannote.core import Annotation, Segment, Timeline
from pyannote.metrics.diarization import DiarizationErrorRate
from scipy.optimize import linear_sum_assignment


ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
EXTRACTIONS = HERE / "artifacts" / "extractions"
RESULTS = HERE / "results"
BATCH = ROOT / "artifacts/transcripts/local/ami20-local-20261208-152422/manifest.json"
SPLIT = ROOT / "experiments/speaker-threshold-pilot/artifacts/all-current-20261127/evaluation_manifest.json"
ANNOTATIONS = ROOT / ".idea-agent/speaker-qa/annotations.zip"
MIN_OVERLAP = 2.0
MIXED_PURITY = 0.8
BOOTSTRAPS = 2000
SEED = 20261209


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def save_csv(path, rows):
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def merge(intervals):
    merged = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    return merged


def annotation(intervals, uri=""):
    result = Annotation(uri=uri)
    for person, spans in sorted(intervals.items()):
        for index, (start, end) in enumerate(merge(spans)):
            result[Segment(start, end), f"{person}-{index}"] = person
    return result


def word_reference(archive, meeting, duration):
    truth, agents = {}, {}
    for person in meeting:
        if person.tag != "speaker":
            continue
        agent, identity = person.get("nxt_agent"), person.get("global_name")
        agents[identity] = agent
        spans = []
        name = f"words/{meeting.get('observation')}.{agent}.words.xml"
        for word in ElementTree.fromstring(archive.read(name)):
            if word.tag.rsplit("}", 1)[-1] != "w":
                continue
            if word.get("starttime") is None or word.get("endtime") is None:
                continue
            start = max(0.0, float(word.get("starttime")))
            end = min(duration, float(word.get("endtime")))
            if end > start:
                spans.append((start, end))
        truth[identity] = merge(spans)
    return truth, agents


def prediction_intervals(record):
    start = float(record["offset_seconds"])
    end = start + float(record["duration_seconds"])
    by_label = defaultdict(list)
    for span in record["segments"]:
        left = max(start, start + float(span["start"]))
        right = min(end, start + float(span["end"]))
        if right > left:
            by_label[span["speaker"]].append((left, right))
    return {label: merge(spans) for label, spans in by_label.items()}


def der_components(truth, prediction, duration):
    reference, hypothesis = annotation(truth), annotation(prediction)
    uem = Timeline([Segment(0, duration)])
    metric = DiarizationErrorRate(collar=0.0, skip_overlap=False)
    details = metric(reference, hypothesis, uem=uem, detailed=True)
    total = float(details["total"])
    result = {
        "reference_seconds": total,
        "miss_seconds": float(details["missed detection"]),
        "false_alarm_seconds": float(details["false alarm"]),
        "confusion_seconds": float(details["confusion"]),
    }
    for name in ("miss", "false_alarm", "confusion"):
        result[f"{name}_rate"] = result[f"{name}_seconds"] / total if total else None
    result["der"] = float(details[metric.name])
    return result, metric.optimal_mapping(reference, hypothesis, uem=uem)


def unit(vector):
    if vector is None:
        return None
    value = np.asarray(vector, dtype=float)
    if value.ndim != 1 or not len(value) or not np.isfinite(value).all():
        return None
    norm = np.linalg.norm(value)
    return value / norm if norm > 0 else None


def overlap(left, right):
    total = 0.0
    i = j = 0
    while i < len(left) and j < len(right):
        total += max(0.0, min(left[i][1], right[j][1]) - max(left[i][0], right[j][0]))
        if left[i][1] <= right[j][1]:
            i += 1
        else:
            j += 1
    return total


def label_clusters(record, truth, partition):
    spans = prediction_intervals(record)
    vectors = record.get("speaker_embeddings") or {}
    rows = []
    for label in sorted(set(spans) | set(vectors)):
        vector = unit(vectors.get(label))
        overlaps = {person: overlap(spans.get(label, []), intervals) for person, intervals in sorted(truth.items())}
        person = max(overlaps, key=overlaps.get) if overlaps and max(overlaps.values()) > 0 else None
        dominant = overlaps[person] if person else 0.0
        total = sum(overlaps.values())
        purity = dominant / total if total else 0.0
        reason = "" if vector is not None and dominant >= MIN_OVERLAP else (
            "invalid_vector" if vector is None else "dominant_reference_overlap_below_2s")
        rows.append({
            "partition": partition, "meeting": record["recording_code"], "part": record["part"],
            "label": label, "person": person, "purity": purity,
            "mixed": bool(person and purity < MIXED_PURITY),
            "overlap_seconds": total, "dominant_overlap_seconds": dominant,
            "valid_vector": vector is not None, "scorable": not reason, "reason": reason,
            "vector": vector,
        })
    return rows


def make_pairs(enroll, probe):
    pairs, decisions = [], []
    gallery = [row for row in enroll if row["scorable"]]
    for query in (row for row in probe if row["scorable"]):
        ranked = []
        for reference in gallery:
            score = float(np.clip(reference["vector"] @ query["vector"], -1.0, 1.0))
            pairs.append({
                "partition": query["partition"], "meeting": query["meeting"],
                "enroll_label": reference["label"], "probe_label": query["label"],
                "enroll_person": reference["person"], "probe_person": query["person"],
                "same": reference["person"] == query["person"], "score": score,
                "enroll_mixed": reference["mixed"], "probe_mixed": query["mixed"],
            })
            ranked.append((score, reference["label"], reference["person"]))
        best = sorted(ranked, key=lambda item: (-item[0], item[1]))[0] if ranked else None
        decisions.append({
            "partition": query["partition"], "meeting": query["meeting"], "probe_label": query["label"],
            "true_person": query["person"], "predicted_person": best[2] if best else None,
            "score": best[0] if best else None, "correct": bool(best and best[2] == query["person"]),
            "mixed": query["mixed"], "gallery_available": bool(gallery),
        })
    return pairs, decisions


def verification_metrics(pairs, threshold):
    same = [row for row in pairs if row["same"]]
    different = [row for row in pairs if not row["same"]]
    true_accepts = sum(row["score"] >= threshold for row in same)
    false_accepts = sum(row["score"] >= threshold for row in different)
    return {
        "same_pairs": len(same), "different_pairs": len(different),
        "true_accepts": true_accepts, "false_accepts": false_accepts,
        "recall": true_accepts / len(same) if same else None,
        "far": false_accepts / len(different) if different else None,
    }


def select_threshold(pairs):
    development = [row for row in pairs if row["partition"] == "development"]
    if not development or not any(row["same"] for row in development) or all(row["same"] for row in development):
        raise ValueError("Development partition must contain both same and different pairs.")
    candidates = sorted({1.000001, *(row["score"] for row in development)}, reverse=True)
    feasible = []
    for threshold in candidates:
        stats = verification_metrics(development, threshold)
        if stats["far"] <= 0.01:
            feasible.append((stats["recall"], threshold, stats))
    _, threshold, stats = max(feasible, key=lambda entry: (entry[0], entry[1]))
    return threshold, stats


def roc_rows(pairs, threshold):
    values = sorted({1.000001, -1.000001, threshold, *(row["score"] for row in pairs)}, reverse=True)
    return [{"threshold": value, **verification_metrics(pairs, value)} for value in values]


def rate_ci(by_meeting, numerator, denominator, meetings):
    totals = np.array([[by_meeting.get(code, {}).get(numerator, 0),
                        by_meeting.get(code, {}).get(denominator, 0)] for code in meetings], dtype=float)
    rng = np.random.default_rng(SEED)
    sampled = totals[rng.integers(0, len(meetings), size=(BOOTSTRAPS, len(meetings)))].sum(axis=1)
    values = sampled[sampled[:, 1] > 0]
    ratios = values[:, 0] / values[:, 1]
    return {"lower": float(np.quantile(ratios, 0.025)), "upper": float(np.quantile(ratios, 0.975)),
            "method": "percentile meeting-cluster bootstrap", "resamples": BOOTSTRAPS,
            "valid_resamples": len(values), "meeting_clusters": len(meetings)} if len(values) else None


def timeline_examples(der_rows, truths, records, mappings, agents):
    ordered = sorted(der_rows, key=lambda row: (row["der"], row["meeting"]))
    selected = [("median_der", ordered[(len(ordered) - 1) // 2]), ("maximum_der", ordered[-1])]
    examples = []
    for selection, row in selected:
        code = row["meeting"]
        duration = float(records[code]["duration_seconds"])
        start, end = max(0.0, duration / 2 - 60), min(duration, duration / 2 + 60)
        reference, prediction = [], []
        for identity, spans in truths[code].items():
            reference.extend({"start": max(start, left), "end": min(end, right), "speaker": agents[code][identity]}
                             for left, right in spans if right > start and left < end)
        for label, spans in prediction_intervals(records[code]).items():
            identity = mappings[code].get(label)
            speaker = agents[code][identity] if identity else f"Unmatched {label}"
            prediction.extend({"start": max(start, left), "end": min(end, right), "speaker": speaker}
                              for left, right in spans if right > start and left < end)
        examples.append({"meeting": code, "selection": selection, "start_seconds": start, "end_seconds": end,
                         "speakers": sorted(set(agents[code].values()) | {span["speaker"] for span in prediction}),
                         "reference": reference, "prediction": prediction})
    return {"selection_rule": "Lower median and maximum full-recording DER; centred 120-second window, independent of local error.",
            "examples": examples}


def transcript_consistency(transcript, record):
    """Reproduce installed WhisperX's max word-overlap rule without relabelling input.

    This compares two model runs. Neither label set is ground truth. Unassigned
    new words remain disagreements instead of inheriting the old speaker label.
    """
    words = [word for segment in transcript.get("segments", []) for word in segment.get("words", [])]
    if not words:
        words = transcript.get("word_segments", [])
    words = [word for word in words if word.get("speaker") and word.get("start") is not None
             and word.get("end") is not None and word["end"] > word["start"]]
    comparisons = []
    for word in words:
        intersections = {}
        for span in record["segments"]:
            intersection = min(word["end"], span["end"]) - max(word["start"], span["start"])
            if intersection > 0:
                label = span["speaker"]
                intersections[label] = intersections.get(label, 0.0) + intersection
        new = max(intersections, key=intersections.get) if intersections else None
        comparisons.append((word["speaker"], new))
    old_labels = sorted({old for old, _ in comparisons})
    new_labels = sorted({new for _, new in comparisons if new is not None})
    counts = np.zeros((len(old_labels), len(new_labels)), dtype=int)
    for old, new in comparisons:
        if new is not None:
            counts[old_labels.index(old), new_labels.index(new)] += 1
    matched_old, matched_new = linear_sum_assignment(-counts)
    agreement = int(counts[matched_old, matched_new].sum())
    mapping = {new_labels[j]: old_labels[i] for i, j in zip(matched_old, matched_new)}
    return {
        "meeting": record["recording_code"], "labelled_timed_words": len(words),
        "new_assigned_words": sum(new is not None for _, new in comparisons),
        "new_unassigned_words": sum(new is None for _, new in comparisons),
        "agreeing_words_after_mapping": agreement,
        "word_label_agreement": agreement / len(words) if words else None,
        "original_word_speaker_clusters": len(old_labels),
        "new_word_speaker_clusters": len(new_labels),
        "new_full_diarization_clusters": len(prediction_intervals(record)),
        "new_to_original_mapping": json.dumps(mapping, sort_keys=True),
    }


def main():
    batch, split = load(BATCH), load(SPLIT)
    codes = sorted(item["id"] for item in batch["items"])
    source_hashes = {item["id"]: item["sha256"] for item in batch["items"]}
    partition = {code: part for part, meetings in split["partitions"].items() for code in meetings}
    if set(partition) != set(codes):
        raise ValueError("Frozen development/test split does not match the 20 batch meetings.")
    records, inputs = {}, []
    for code in codes:
        records[code] = {}
        for part in ("full", "enroll", "probe"):
            path = EXTRACTIONS / code / f"{part}.json"
            record = load(path)
            if (record["source_sha256"] != source_hashes[code]
                    or record["recording_code"] != code or record["part"] != part
                    or record.get("ground_truth_assistance")):
                raise ValueError(f"Extraction provenance mismatch: {path}")
            records[code][part] = record
            inputs.append({"path": str(path.relative_to(ROOT)), "sha256": digest(path)})
        enroll, probe = records[code]["enroll"], records[code]["probe"]
        gap = probe["offset_seconds"] - (enroll["offset_seconds"] + enroll["duration_seconds"])
        full = records[code]["full"]
        if (abs(gap - 10.0) > 0.001 or full["offset_seconds"] != 0 or enroll["offset_seconds"] != 0
                or abs(probe["offset_seconds"] + probe["duration_seconds"] - full["duration_seconds"]) > 0.001):
            raise ValueError(f"Expected independent halves separated by 10 seconds: {code}")
    archive = zipfile.ZipFile(ANNOTATIONS)
    meetings = {meeting.get("observation"): meeting for meeting in ElementTree.fromstring(archive.read("corpusResources/meetings.xml"))}
    truths, agents, ders, mappings, clusters, pairs, decisions, coverage = {}, {}, [], {}, [], [], [], []
    consistency, transcript_inputs = [], []
    for code in codes:
        truth, agent = word_reference(archive, meetings[code], records[code]["full"]["duration_seconds"])
        truths[code], agents[code] = truth, agent
        detail, mapping = der_components(truth, prediction_intervals(records[code]["full"]), records[code]["full"]["duration_seconds"])
        ders.append({"meeting": code, "partition": partition[code], **detail,
                     "reference_speakers": sum(bool(spans) for spans in truth.values()),
                     "predicted_speakers": len(prediction_intervals(records[code]["full"]))})
        mappings[code] = mapping
        transcript_path = BATCH.parent / "results" / code / "audio.json"
        consistency.append(transcript_consistency(load(transcript_path), records[code]["full"]))
        transcript_inputs.append({"path": str(transcript_path.relative_to(ROOT)), "sha256": digest(transcript_path)})
        enroll = label_clusters(records[code]["enroll"], truth, partition[code])
        probe = label_clusters(records[code]["probe"], truth, partition[code])
        clusters.extend(enroll + probe)
        new_pairs, new_decisions = make_pairs(enroll, probe)
        pairs.extend(new_pairs)
        decisions.extend(new_decisions)
        for identity in sorted(truth):
            row = {"meeting": code, "partition": partition[code], "person": identity, "agent": agent[identity]}
            for part, rows in (("enroll", enroll), ("probe", probe)):
                available = [cluster for cluster in rows if cluster["person"] == identity and cluster["scorable"]]
                row[f"{part}_covered"] = bool(available)
                row[f"{part}_unmixed_covered"] = any(not cluster["mixed"] for cluster in available)
                start = records[code][part]["offset_seconds"]
                end = start + records[code][part]["duration_seconds"]
                row[f"{part}_reference_seconds"] = overlap(truth[identity], [[start, end]])
                row[f"{part}_missing_reason"] = "" if available else (
                    "no_reference_speech_in_half" if row[f"{part}_reference_seconds"] == 0
                    else "no_scorable_dominant_identity_cluster")
            row["both_covered"] = row["enroll_covered"] and row["probe_covered"]
            coverage.append(row)
    threshold, dev_stats = select_threshold(pairs)
    test_pairs = [row for row in pairs if row["partition"] == "test"]
    test_stats = verification_metrics(test_pairs, threshold)
    point = {"threshold": threshold,
             "selection_rule": "Development FAR <= 1%; maximize same-person recall, then choose the highest threshold.",
             "development": dev_stats, "test": test_stats,
             "operational": dev_stats["true_accepts"] > 0}
    by_meeting = {}
    for code in codes:
        stats = verification_metrics([row for row in pairs if row["meeting"] == code], threshold)
        ds = [row for row in decisions if row["meeting"] == code]
        cv = [row for row in coverage if row["meeting"] == code]
        by_meeting[code] = {**stats, "top1_correct": sum(row["correct"] for row in ds), "top1_probes": len(ds),
                            "people_expected": len(cv), "people_both_covered": sum(row["both_covered"] for row in cv)}
    pooled = {key: sum(row[key] for row in ders) for key in ("reference_seconds", "miss_seconds", "false_alarm_seconds", "confusion_seconds")}
    pooled["error_seconds"] = sum(pooled[key] for key in ("miss_seconds", "false_alarm_seconds", "confusion_seconds"))
    pooled["der"] = pooled["error_seconds"] / pooled["reference_seconds"]
    der_groups = {row["meeting"]: {**row, "error_seconds": row["miss_seconds"] + row["false_alarm_seconds"] + row["confusion_seconds"]} for row in ders}
    pooled["ci95"] = rate_ci(der_groups, "error_seconds", "reference_seconds", codes)
    partitions = {}
    for part in ("development", "test"):
        ms = sorted(code for code in codes if partition[code] == part)
        stats = verification_metrics([row for row in pairs if row["partition"] == part], threshold)
        ds = [row for row in decisions if row["partition"] == part]
        cv = [row for row in coverage if row["partition"] == part]
        cs = [row for row in clusters if row["partition"] == part]
        partitions[part] = {**stats, "meetings": len(ms),
            "top1_correct": sum(row["correct"] for row in ds), "top1_probes": len(ds),
            "top1_accuracy": sum(row["correct"] for row in ds) / len(ds) if ds else None,
            "people_expected": len(cv), "people_both_covered": sum(row["both_covered"] for row in cv),
            "people_enroll_covered": sum(row["enroll_covered"] for row in cv),
            "people_probe_covered": sum(row["probe_covered"] for row in cv),
            "dominant_person_coverage": sum(row["both_covered"] for row in cv) / len(cv),
            "clusters": len(cs), "scorable_clusters": sum(row["scorable"] for row in cs),
            "mixed_scorable_clusters": sum(row["mixed"] and row["scorable"] for row in cs),
            "unscorable_reasons": dict(Counter(row["reason"] for row in cs if row["reason"])),
            "ci95": {
                "far": rate_ci(by_meeting, "false_accepts", "different_pairs", ms),
                "recall": rate_ci(by_meeting, "true_accepts", "same_pairs", ms),
                "top1_accuracy": rate_ci(by_meeting, "top1_correct", "top1_probes", ms),
                "dominant_person_coverage": rate_ci(by_meeting, "people_both_covered", "people_expected", ms),
            }}
    agreement_words = sum(row["agreeing_words_after_mapping"] for row in consistency)
    labelled_words = sum(row["labelled_timed_words"] for row in consistency)
    summary = {"status": "complete", "meetings": len(codes), "people_expected": len(coverage),
        "evaluated_output": "Fresh automatic diarization of the same source audio; original transcription remains read-only.",
        "transcript_consistency": {
            "purpose": "Model-run agreement diagnostic, not ground-truth accuracy and not part of DER.",
            "word_assignment": "Installed WhisperX max summed word/diarization time overlap; fill_nearest=False; no inherited old labels",
            "mapping": "one-to-one Hungarian maximizing word-label agreement independently per meeting",
            "labelled_timed_words": labelled_words, "agreeing_words_after_mapping": agreement_words,
            "word_label_agreement": agreement_words / labelled_words if labelled_words else None},
        "reference_kind": "AMI only_words: positive-duration w intervals; overlap/touching intervals unioned per speaker; no silence bridging",
        "der_protocol": {"collar_seconds": 0.0, "skip_overlap": False, "uem": "0..decoded audio duration", "label_mapping": "one-to-one Hungarian"},
        "verification_protocol": {"pair_scope": "same meeting, independently diarized first/second halves with 10s gap",
            "truth_assignment": "dominant global person by summed reference-word overlap; scoring only",
            "minimum_dominant_overlap_seconds": MIN_OVERLAP, "mixed_purity_below": MIXED_PURITY,
            "mixed_clusters": "retained in pairs and top1; separately counted", "figures_c_d_partition": "test",
            "top1_denominator": "all scorable probe clusters, including mixed and probes with no correct enrollment",
            "coverage_definition": "fraction of metadata people with a scorable dominant-identity cluster in both halves; not diarization recall"},
        "der_pooled": pooled, "threshold": threshold, "threshold_operational": point["operational"],
        "coverage_all_20": {
            "people_expected": len(coverage),
            "people_enroll_covered": sum(row["enroll_covered"] for row in coverage),
            "people_probe_covered": sum(row["probe_covered"] for row in coverage),
            "people_both_covered": sum(row["both_covered"] for row in coverage),
            "dominant_person_coverage": sum(row["both_covered"] for row in coverage) / len(coverage),
            "ci95": rate_ci(by_meeting, "people_both_covered", "people_expected", codes)},
        "partitions": partitions,
        "limitations": ["20 selected excerpts; not the official complete AMI test benchmark.",
            "The diarization/embedding models may have seen AMI during training.",
            "All 80 identities are distinct across these 20 meetings; no cross-meeting same-person validation.",
            "Mixed clusters have a dominant identity for scoring, not an unambiguous clean-person label.",
            "Pair and Top1 results are conditional on scorable clusters; missing people remain visible in coverage.",
            "Meeting-cluster bootstrap intervals are descriptive; zero observed errors or a zero-width interval do not establish zero risk."]}
    RESULTS.mkdir(parents=True, exist_ok=True)
    save_csv(RESULTS / "der_by_meeting.csv", ders)
    save_csv(RESULTS / "transcript_consistency.csv", consistency)
    save_json(RESULTS / "der_mapping.json", mappings)
    save_json(RESULTS / "timeline.json", timeline_examples(ders, truths, {code: records[code]["full"] for code in codes}, mappings, agents))
    save_csv(RESULTS / "clusters.csv", [{key: value for key, value in row.items() if key != "vector"} for row in clusters])
    save_csv(RESULTS / "pairs.csv", pairs)
    save_csv(RESULTS / "top1.csv", decisions)
    save_csv(RESULTS / "coverage.csv", coverage)
    save_csv(RESULTS / "roc.csv", roc_rows(test_pairs, threshold))
    save_json(RESULTS / "operating_point.json", point)
    save_json(RESULTS / "summary.json", summary)
    save_json(RESULTS / "scoring_manifest.json", {
        "python_packages": {name: importlib.metadata.version(name) for name in ("pyannote.metrics", "pyannote.core", "numpy")},
        "score_script_sha256": digest(Path(__file__)), "annotations_sha256": digest(ANNOTATIONS),
        "batch_manifest_sha256": digest(BATCH), "frozen_split_sha256": digest(SPLIT), "extractions": inputs,
        "original_transcripts": transcript_inputs,
        "bootstrap_seed": SEED, "bootstrap_resamples": BOOTSTRAPS})
    print(json.dumps({"der_pooled": pooled, "threshold": threshold, "test": partitions["test"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
