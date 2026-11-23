"""Evaluate existing real AMI voice artifacts against official time annotations.

Does not retranscribe audio or change production enrollments/calibration.
"""

import json
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from uuid import NAMESPACE_URL, uuid5

import app as service


def labeled_vectors(archive, directory, observation, clip_offset=65):
    metadata = ET.fromstring(archive.read("corpusResources/meetings.xml"))
    meeting = next(m for m in metadata if m.get("observation") == observation)
    intervals = {}
    for person in meeting:
        agent, identity = person.get("nxt_agent"), person.get("global_name")
        if not agent or not identity:
            continue
        filename = f"segments/{observation}.{agent}.segments.xml"
        intervals[identity] = [(float(s.get("transcriber_start")), float(s.get("transcriber_end")))
                               for s in ET.fromstring(archive.read(filename))]
    audio = json.loads((directory / "audio.json").read_text(encoding="utf-8"))
    result = {}
    for label, vector in audio.get("speaker_embeddings", {}).items():
        overlap = Counter()
        for segment in audio["segments"]:
            if segment.get("speaker") != label:
                continue
            start, end = segment["start"] + clip_offset, segment["end"] + clip_offset
            for identity, spans in intervals.items():
                overlap[identity] += sum(max(0, min(end, b)-max(start, a)) for a, b in spans)
        ranked = overlap.most_common()
        if ranked and ranked[0][1] > 0:
            purity = ranked[0][1] / sum(overlap.values())
            result[label] = {"identity": ranked[0][0], "purity": round(purity, 4), "vector": vector}
    return result


def main():
    qa = service.pipeline.DATA_DIR / "speaker-qa"
    with zipfile.ZipFile(qa / "annotations.zip") as archive:
        data = {name: labeled_vectors(archive, qa / name, observation) for name, observation in (
            ("enroll", "ES2003a"), ("cal", "ES2003b"), ("holdout", "ES2003c"),
            ("holdout_unknown", "ES2007a"))}
        for observation in ("ES2010a", "ES2013a"):
            directory = service.pipeline.DATA_DIR / "eval-five-meetings" / observation
            if (directory / "audio.json").is_file():
                data[observation] = labeled_vectors(archive, directory, observation, clip_offset=0)
    references = [(name, label, item) for name in data if name not in {"holdout", "holdout_unknown"} for label, item in data[name].items()
                  if item["purity"] >= 0.7]
    known = {item["identity"] for _, _, item in references}
    report = {"scope": "Existing 90-second WhisperX artifacts, clip offset 65s; no fresh ASR run",
              "annotation": "AMI official segments and global speaker IDs", "minimum_label_purity": 0.7,
              "enrolled_people": len(known), "counts": {}, "cases": []}
    counts = Counter()
    with tempfile.TemporaryDirectory(prefix="ideaagent-real-voice-") as temp:
        root = Path(temp)
        with patch.object(service, "DATA_DIR", root), patch.object(service, "MEETING_DIR", root / "meetings"), \
             patch.object(service, "DB_PATH", root / "db.sqlite3"):
            store = service.memory_store()
            with service.connect() as db:
                for identity in known:
                    person_id = str(uuid5(NAMESPACE_URL, identity))
                    db.execute("INSERT INTO people(id,name,created_at) VALUES (?,?,?)", (person_id, identity, service.iso_now()))
                for name, label, item in references:
                    db.execute("INSERT INTO voice_samples VALUES (?,?,?,?,?,?)", (
                        str(uuid5(NAMESPACE_URL, item["identity"])), name, label,
                        service.pipeline.SPEAKER_MODEL, json.dumps(item["vector"]), "public-annotation-eval"))
            for name in ("holdout", "holdout_unknown"):
                audio = json.loads((qa / name / "audio.json").read_text(encoding="utf-8"))
                meeting_id = service.create_meeting("Public AMI evaluation", "existing-artifact")
                service.pipeline.save_json(service.meeting_folder(meeting_id) / "audio.json", audio)
                chunks = service.pipeline.load_transcript(service.meeting_folder(meeting_id) / "audio.json")
                results = store.identify(meeting_id, chunks)
                for row in results:
                    label = data[name].get(row["label"])
                    if not label or label["purity"] < 0.7:
                        counts["ambiguous_annotation_excluded"] += 1
                        continue
                    is_known = label["identity"] in known
                    expected_id = str(uuid5(NAMESPACE_URL, label["identity"]))
                    if is_known:
                        outcome = "familiar_correct" if row["person_id"] == expected_id else (
                            "wrong_identity" if row["method"] == "automatic" else "familiar_unmatched")
                    else:
                        outcome = "unknown_false_accept" if row["method"] == "automatic" else "unknown_not_linked_to_known"
                    counts[outcome] += 1
                    report["cases"].append({"recording": name, "label": row["label"], "purity": label["purity"],
                        "score": row["score"], "method": row["method"], "outcome": outcome})
    report["counts"] = dict(counts)
    output = Path(__file__).parent / "private" / "verification"
    output.mkdir(parents=True, exist_ok=True)
    service.pipeline.save_json(output / "real-voice-results.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
