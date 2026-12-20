"""Meeting-level person matching from saved JSON and embeddings; no model imports."""

import csv
import hashlib
import json
from pathlib import Path
import time
from xml.etree import ElementTree
import zipfile

import numpy as np


ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
BATCH = ROOT / "artifacts/transcripts/local/ami20-local-20261208-152422"
REFERENCES = ROOT / "experiments/speaker-attribution-step1/artifacts/run-20261208/extractions"
ANNOTATIONS = ROOT / ".idea-agent/speaker-qa/annotations.zip"
OUT = HERE / "meeting-results"
PURITY = 0.8


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def union(intervals):
    result = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if result and start <= result[-1][1]:
            result[-1][1] = max(result[-1][1], end)
        else:
            result.append([start, end])
    return result


def overlap(left, right):
    i = j = 0
    seconds = 0.0
    while i < len(left) and j < len(right):
        seconds += max(0.0, min(left[i][1], right[j][1]) - max(left[i][0], right[j][0]))
        if left[i][1] <= right[j][1]:
            i += 1
        else:
            j += 1
    return seconds


def unit(values):
    if values is None:
        return None
    array = np.asarray(values, dtype=float)
    if array.shape != (256,) or not np.isfinite(array).all():
        return None
    norm = np.linalg.norm(array)
    return array / norm if norm > 0 else None


def reference_gallery(records, people):
    gallery, counts = {}, {}
    for person in people:
        vectors = []
        for record in records:
            for label, metadata in record["oracle_speaker_metadata"].items():
                if metadata["global_id"] == person:
                    vector = unit(record["speaker_embeddings"].get(label))
                    if vector is not None:
                        vectors.append(vector)
        vector = unit(np.mean(vectors, axis=0)) if vectors else None
        if vector is not None:
            gallery[person] = vector
        counts[person] = len(vectors)
    return gallery, counts


def saved_words(transcript):
    words = [word for segment in transcript.get("segments", []) for word in segment.get("words", [])]
    return words or transcript.get("word_segments", [])


def transcript_clusters(transcript, duration):
    labels = {segment["speaker"] for segment in transcript.get("segments", []) if segment.get("speaker")}
    labels.update(transcript.get("speaker_embeddings") or {})
    intervals = {}
    timed_words = {}
    for word in saved_words(transcript):
        label = word.get("speaker")
        if not label:
            continue
        labels.add(label)
        if word.get("start") is None or word.get("end") is None:
            continue
        start, end = max(0.0, float(word["start"])), min(duration, float(word["end"]))
        if end > start:
            intervals.setdefault(label, []).append((start, end))
            timed_words[label] = timed_words.get(label, 0) + 1
    return {label: union(intervals.get(label, [])) for label in sorted(labels)}, timed_words


def official_people(archive, meeting, duration):
    truth, agents = {}, {}
    for speaker in meeting:
        if speaker.tag != "speaker":
            continue
        agent, person = speaker.get("nxt_agent"), speaker.get("global_name")
        agents[person] = agent
        intervals = []
        for word in ElementTree.fromstring(archive.read(f"words/{meeting.get('observation')}.{agent}.words.xml")):
            if word.tag.rsplit("}", 1)[-1] != "w" or word.get("starttime") is None or word.get("endtime") is None:
                continue
            start = max(0.0, float(word.get("starttime")))
            end = min(duration, float(word.get("endtime")))
            if end > start:
                intervals.append((start, end))
        truth[person] = union(intervals)
    return truth, agents


def match_cluster(label, intervals, query, truth, gallery):
    overlaps = {person: overlap(intervals, spans) for person, spans in sorted(truth.items())}
    total = sum(overlaps.values())
    person = max(overlaps, key=overlaps.get) if total > 0 else None
    purity = overlaps[person] / total if person else None
    vector = unit(query)
    scores = {name: float(np.clip(vector @ reference, -1, 1)) for name, reference in sorted(gallery.items())} if vector is not None else {}
    predicted = max(scores, key=scores.get) if scores else None
    scorable = person is not None and person in gallery and predicted is not None
    selected_correct = predicted == person if scorable else None
    mixed = purity < PURITY if purity is not None else None
    reasons = []
    if person is None:
        reasons.append("no_reference_word_overlap")
    if vector is None:
        reasons.append("missing_or_invalid_query_embedding")
    if person is not None and person not in gallery:
        reasons.append("missing_reference_for_true_person")
    if not gallery:
        reasons.append("empty_reference_gallery")
    return {
        "system_speaker": label, "true_person": person, "purity": purity,
        "reference_overlap_seconds": total,
        "predicted_person": predicted, "cosine_similarity": scores.get(predicted),
        "mixed": mixed, "identity_scorable": scorable,
        "identity_correct": selected_correct,
        "clearly_matched": bool(scorable and selected_correct and not mixed),
        "reason": ";".join(reasons),
    }, overlaps, scores


def recovered_people(rows):
    return {row["true_person"] for row in rows if row["clearly_matched"]}


def main():
    started = time.perf_counter()
    manifest = load(BATCH / "manifest.json")
    expected = [item["id"] for item in manifest["items"]]
    mappings, meetings, people_rows, overlaps_rows, score_rows, provenance = [], [], [], [], [], []
    input_paths = [BATCH / "manifest.json", ANNOTATIONS]
    with zipfile.ZipFile(ANNOTATIONS) as archive:
        metadata = {m.get("observation"): m for m in ElementTree.fromstring(archive.read("corpusResources/meetings.xml"))}
        for item in sorted(manifest["items"], key=lambda row: row["id"]):
            code = item["id"]
            path = BATCH / "results" / code / "audio.json"
            transcript = load(path)
            truth, agents = official_people(archive, metadata[code], item["duration_seconds"])
            reference_paths = [REFERENCES / code / f"{part}.json" for part in ("enroll", "probe")]
            records = [load(p) for p in reference_paths]
            if any(r["source_sha256"] != item["sha256"] or not r.get("ground_truth_assistance") for r in records):
                raise ValueError(f"Saved reference provenance mismatch: {code}")
            gallery, reference_counts = reference_gallery(records, truth)
            clusters, word_counts = transcript_clusters(transcript, item["duration_seconds"])
            timed_words = [w for w in saved_words(transcript) if w.get("start") is not None
                           and w.get("end") is not None and w["end"] > w["start"]]
            query_vectors = transcript.get("speaker_embeddings") or {}
            local = []
            for label, spans in clusters.items():
                row, overlaps, scores = match_cluster(label, spans, query_vectors.get(label), truth, gallery)
                row = {"meeting": code, **row, "true_agent": agents.get(row["true_person"]),
                       "predicted_agent": agents.get(row["predicted_person"]), "timed_words": word_counts.get(label, 0)}
                local.append(row)
                for person in truth:
                    overlaps_rows.append({"meeting": code, "system_speaker": label, "person": person,
                                          "agent": agents[person], "overlap_seconds": overlaps[person]})
                    score_rows.append({"meeting": code, "system_speaker": label, "person": person,
                                       "agent": agents[person], "cosine_similarity": scores.get(person)})
            recovered = recovered_people(local)
            identity_matched = {r["true_person"] for r in local if r["identity_correct"] is True}
            voice_complete = bool(clusters) and all(unit(query_vectors.get(label)) is not None for label in clusters) and len(gallery) == len(truth)
            rate = len(recovered) / len(truth)
            meetings.append({"meeting": code, "true_people": len(truth), "predicted_clusters": len(clusters),
                             "correct_people": len(recovered), "people_rate": rate if voice_complete else None,
                             "identity_matched_people": len(identity_matched),
                             "identity_people_rate": len(identity_matched) / len(truth) if voice_complete else None,
                             "people_rate_all_expected": rate, "voice_scorable": voice_complete,
                             "query_embeddings": sum(unit(query_vectors.get(label)) is not None for label in clusters),
                             "reference_people": len(gallery), "identity_scorable_clusters": sum(r["identity_scorable"] for r in local),
                             "identity_correct_clusters": sum(r["identity_correct"] is True for r in local),
                             "mixed_clusters": sum(r["mixed"] is True for r in local),
                             "clearly_matched_clusters": sum(r["clearly_matched"] for r in local)})
            meetings[-1].update(timed_words=len(timed_words), unassigned_timed_words=sum(not w.get("speaker") for w in timed_words))
            for person in sorted(truth):
                relevant = [r for r in local if r["true_person"] == person]
                matched = [r["system_speaker"] for r in relevant if r["clearly_matched"]]
                identity_clusters = [r["system_speaker"] for r in relevant if r["identity_correct"] is True]
                people_rows.append({"meeting": code, "person": person, "agent": agents[person],
                                    "recovered": person in recovered, "matched_clusters": ";".join(matched),
                                    "identity_matched": person in identity_matched,
                                    "identity_matched_clusters": ";".join(identity_clusters),
                                    "dominant_clusters": ";".join(r["system_speaker"] for r in relevant),
                                    "reference_vectors": reference_counts[person],
                                    "reason": "" if matched else (
                                        "missing_meeting_embeddings" if not query_vectors else
                                        "missing_reference_embedding" if person not in gallery else
                                        "no_dominant_cluster" if not relevant else
                                        "no_clear_correct_match")})
            mappings.extend(local)
            input_paths.extend([path, *reference_paths])
            provenance.append({"meeting": code, "transcript_path": str(path.relative_to(ROOT)),
                               "source_audio_sha256": item["sha256"], "reference_people": len(gallery)})
    scorable = [row for row in meetings if row["voice_scorable"]]
    correct = sum(row["correct_people"] for row in meetings)
    matched_identity_people = sum(row["identity_matched_people"] for row in meetings)
    identity_rows = [row for row in mappings if row["identity_scorable"]]
    total_people = len(people_rows)
    assert len(meetings) == len(expected) == 20 and total_people == 80
    assert len({row["person"] for row in people_rows}) == 80
    assert correct == sum(row["recovered"] for row in people_rows)
    summary = {
        "status": "complete", "scope": "within-meeting post-meeting person matching on saved outputs",
        "model_inference_executed": False, "elapsed_seconds": round(time.perf_counter() - started, 3),
        "meetings": len(meetings), "people_expected": total_people,
        "voice_complete_meetings": len(scorable), "missing_meeting_embeddings": [r["meeting"] for r in meetings if r["query_embeddings"] == 0],
        "people_recovered": correct, "people_recovery_all_expected": correct / total_people,
        "identity_matched_people": matched_identity_people,
        "identity_people_match_all_expected": matched_identity_people / total_people,
        "identity_people_match_voice_complete": sum(r["identity_matched_people"] for r in scorable) / sum(r["true_people"] for r in scorable),
        "identity_people_with_only_mixed_clusters": matched_identity_people - correct,
        "people_in_voice_complete_meetings": sum(r["true_people"] for r in scorable),
        "people_recovered_in_voice_complete_meetings": sum(r["correct_people"] for r in scorable),
        "people_recovery_voice_complete": sum(r["correct_people"] for r in scorable) / sum(r["true_people"] for r in scorable),
        "predicted_clusters": len(mappings), "identity_scorable_clusters": len(identity_rows),
        "identity_correct_clusters": sum(r["identity_correct"] for r in identity_rows),
        "identity_selection_accuracy": sum(r["identity_correct"] for r in identity_rows) / len(identity_rows),
        "mixed_clusters": sum(r["mixed"] is True for r in mappings),
        "unassigned_timed_words": sum(r["unassigned_timed_words"] for r in meetings),
        "unassigned_word_policy": "Keep unassigned; no inherited segment labels or new word assignments",
        "clearly_matched_clusters": sum(r["clearly_matched"] for r in mappings),
        "purity_threshold": PURITY, "reference_aggregation": "L2 each valid existing vector, equal mean per global ID, then L2",
        "identity_candidates": "actual people in the same meeting; independent argmax for each cluster, no forced assignment",
        "missing_values": "blank plotted rate means unavailable; all-expected recovery reports missing people as not demonstrated",
        "limitations": ["Reference voices overlap the query recording; sample-level functional check, not independent recognition validation.",
                        "Purity uses reference speech-overlap seconds; not whole-audio cleanliness.",
                        "A clearly matched cluster requires correct voice identity and purity >= 0.8.",
                        "Identity-selection accuracy includes mixed clusters and is conditional on scorable clusters.",
                        "The 20 meetings have distinct people; no cross-meeting same-person result is claimed."],
    }
    OUT.mkdir(exist_ok=True)
    write_csv(OUT / "meeting_mapping.csv", mappings)
    write_csv(OUT / "people.csv", people_rows)
    write_csv(OUT / "meetings.csv", meetings)
    write_csv(OUT / "cluster_person_overlap.csv", overlaps_rows)
    write_csv(OUT / "cosine_scores.csv", score_rows)
    write_json(OUT / "summary.json", summary)
    write_json(OUT / "manifest.json", {
        "python_module_dependencies": ["standard library", "numpy"],
        "script_sha256": digest(Path(__file__)), "plan_sha256": digest(HERE / "PLAN.md"),
        "input_files": [{"path": str(p.relative_to(ROOT)), "sha256": digest(p)} for p in input_paths],
        "recordings": provenance,
    })
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
