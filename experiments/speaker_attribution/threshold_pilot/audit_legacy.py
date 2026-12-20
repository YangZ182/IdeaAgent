"""Audit saved AMI embeddings; no model calls or production calibration writes."""

import csv
import hashlib
import json
import math
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / ".idea-agent" / "speaker-qa"
OUTPUT = Path(__file__).resolve().parent / "artifacts" / "legacy-audit-20261127"
CASES = [
    ("enroll", "ES2003a", "self_control"),
    ("cal", "ES2003b", "development"),
    ("cal_unknown", "ES2004a", "development"),
    ("holdout", "ES2003c", "holdout"),
    ("holdout_unknown", "ES2007a", "holdout"),
]


def cosine(first, second):
    if len(first) != len(second) or not all(math.isfinite(x) for x in [*first, *second]):
        return None
    norm = math.hypot(*first) * math.hypot(*second)
    return math.fsum(a * b for a, b in zip(first, second)) / norm if norm else None


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    calibration_path = ROOT / ".idea-agent" / "speaker_calibration.json"
    calibration = json.loads(calibration_path.read_text(encoding="utf-8"))
    (OUTPUT / "calibration_snapshot.json").write_text(
        json.dumps(calibration, indent=2, ensure_ascii=False), encoding="utf-8")
    reference = next(iter(json.loads((SOURCE / "enroll" / "audio.json").read_text(
        encoding="utf-8"))["speaker_embeddings"].values()))
    rows, hashes = [], {}
    with zipfile.ZipFile(SOURCE / "annotations.zip") as archive:
        meetings = ElementTree.fromstring(archive.read("corpusResources/meetings.xml"))
        identities = {meeting.get("observation"): {
            speaker.get("nxt_agent"): speaker.get("global_name") for speaker in meeting
            if speaker.tag == "speaker"} for meeting in meetings}
        for folder, code, split in CASES:
            path = SOURCE / folder / "audio.json"
            hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
            data = json.loads(path.read_text(encoding="utf-8"))
            words = []
            for agent, person in identities[code].items():
                for word in ElementTree.fromstring(archive.read(f"words/{code}.{agent}.words.xml")):
                    if word.get("starttime") is not None and word.get("endtime") is not None:
                        words.append((float(word.get("starttime")), float(word.get("endtime")), person))
            for label, vector in data["speaker_embeddings"].items():
                overlaps = {}
                for segment in data["segments"]:
                    if segment.get("speaker") != label:
                        continue
                    for start, end, person in words:
                        overlap = max(0, min(segment["end"] + 65, end) - max(segment["start"] + 65, start))
                        overlaps[person] = overlaps.get(person, 0) + overlap
                total = sum(overlaps.values())
                dominant = max(overlaps, key=overlaps.get) if total else None
                score = cosine(reference, vector)
                rows.append({"split": split, "meeting": code, "cluster": label,
                             "dominant_person": dominant, "dominant_word_overlap_fraction":
                             overlaps[dominant] / total if total else None,
                             "target_word_overlap_fraction": overlaps.get("MEE009", 0) / total if total else None,
                             "comparison": "same" if dominant == "MEE009" else "different",
                             "valid": score is not None, "cosine": score})
    with (OUTPUT / "scores.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2), layout="constrained")
    colors = {"same": "#17685c", "different": "#bd5445"}
    valid = [row for row in rows if row["valid"]]
    for index, row in enumerate(valid):
        marker = "*" if row["split"] == "self_control" else "o"
        axes[0].scatter(row["cosine"], index, color=colors[row["comparison"]], marker=marker, s=75)
        axes[0].annotate(f"{row['cosine']:.3f}", (row["cosine"], index), xytext=(5, 5), textcoords="offset points", fontsize=8)
    axes[0].set_yticks(range(len(valid)), [f"{row['meeting']} {row['cluster']}" for row in valid], fontsize=8)
    axes[0].axvline(calibration["min_similarity"], color="#6b7280", linestyle="--", label="Current threshold = 0.5")
    axes[0].set(xlim=(-0.04, 1.12), xlabel="Cosine similarity", title="A  Saved scores, recomputed")
    axes[0].legend(loc="upper right", fontsize=8)
    axes[0].text(0, -0.22, "Green: target; red: non-target\nStar: self-comparison (excluded from evaluation)", transform=axes[0].transAxes, fontsize=8)

    held = [row for row in valid if row["split"] == "holdout"]
    same = [row["cosine"] for row in held if row["comparison"] == "same"]
    different = [row["cosine"] for row in held if row["comparison"] == "different"]
    threshold = np.linspace(0, 1, 1001)
    far = np.array([sum(score >= value for score in different) / len(different) for value in threshold])
    frr = np.array([sum(score < value for score in same) / len(same) for value in threshold])
    axes[1].plot(threshold, far * 100, color=colors["different"], label=f"False accept (n={len(different)})")
    axes[1].plot(threshold, frr * 100, color=colors["same"], label=f"False reject (n={len(same)})")
    axes[1].axvspan(max(different), min(same), alpha=0.12, color="#17685c")
    axes[1].axvline(0.5, color="#6b7280", linestyle="--")
    axes[1].set(xlabel="Cosine threshold", ylabel="Observed error (%)", ylim=(-3, 103), title="B  Tiny holdout: no unique optimum")
    axes[1].legend(fontsize=8)
    axes[1].text(0, -0.22, "Only 1 target + 3 non-target clusters.\nA broad zero-error interval does not validate 0.5.", transform=axes[1].transAxes, fontsize=8)

    counts = np.arange(1, 601)
    upper = (1 - np.power(0.05, 1 / counts)) * 100
    axes[2].plot(counts, upper, color="#315b95")
    for count in (3, 60, 299):
        value = (1 - 0.05 ** (1 / count)) * 100
        axes[2].scatter(count, value, color="#315b95", s=25)
        axes[2].annotate(f"n={count}: {value:.3g}%", (count, value), xytext=(8, 7), textcoords="offset points", fontsize=8)
    axes[2].axhline(1, color="#bd5445", linestyle="--", label="1% reference target")
    axes[2].set(xlabel="Independent non-target trials, all with zero errors", ylabel="One-sided 95% upper bound (%)",
                xscale="log", yscale="log", xlim=(1, 950), title="C  Sample-size reference (theory)")
    axes[2].legend(fontsize=8)
    axes[2].text(0, -0.22, "Binomial independence assumed for this curve.\nCorrelated pairs do not count as independent trials.", transform=axes[2].transAxes, fontsize=8)
    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(alpha=0.15)
    fig.suptitle("Legacy speaker-threshold audit: small pilot evidence, not a validated operating threshold", fontsize=13)
    fig.savefig(OUTPUT / "legacy_threshold_audit.png", dpi=180, bbox_inches="tight")
    fig.savefig(OUTPUT / "legacy_threshold_audit.svg", bbox_inches="tight")
    plt.close(fig)
    hashes[str(calibration_path.relative_to(ROOT))] = hashlib.sha256(calibration_path.read_bytes()).hexdigest()
    hashes[str((SOURCE / "annotations.zip").relative_to(ROOT))] = hashlib.sha256((SOURCE / "annotations.zip").read_bytes()).hexdigest()
    summary = {"source_sha256": hashes, "self_cosine": cosine(reference, reference),
               "development_valid": sum(row["valid"] and row["split"] == "development" for row in rows),
               "invalid_zero_vectors": sum(not row["valid"] for row in rows),
               "holdout_target_trials": len(same), "holdout_non_target_trials": len(different),
               "zero_error_threshold_interval": {"lower_exclusive": max(different), "upper_inclusive": min(same)},
               "independent_binomial_upper_95_for_zero_of_three": 1 - 0.05 ** (1 / 3),
               "independent_zero_error_trials_for_upper_below_one_percent": math.ceil(math.log(0.05) / math.log(0.99)),
               "identity_audit": "Dominant overlap of diarization segments with AMI timed words; mixed clusters retained and disclosed. This is not an audio purity estimate.",
               "threshold_provenance": "No selection script located; 0.5 is stored in legacy calibration metadata. No ROC/DET or cost-based selection evidence found.",
               "production_config_changed": False}
    (OUTPUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"output": str(OUTPUT), "self_cosine": summary["self_cosine"], "rows": len(rows)}, ensure_ascii=True))


if __name__ == "__main__":
    main()
