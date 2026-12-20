"""Step 1 within-meeting speaker classification: annotation-assisted clean embeddings.

Reuses the interval-extraction and aggregation logic of the existing
experiments/speaker-threshold-pilot/extract_annotated.py:
AMI manual utterance intervals minus other-speaker overlaps;
first 30 clean seconds/person/part; non-overlapping 10-second blocks;
duration-weighted raw mean then L2 normalization.

Documented differences from the original run (not silent):
- Only the 20 data/datasets/AMI*.m4a recordings (ES2003b/c excluded).
- Only enroll (first half) + probe (second half); the archival "full" part is skipped.
- ES2003a is reused from the prior run after provenance verification.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import logging
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any
from xml.etree import ElementTree
import zipfile

PILOT = Path(__file__).resolve().parents[1] / "speaker-threshold-pilot"
sys.path.insert(0, str(PILOT))
from extract_annotated import merge, subtract, clip, first_samples  # noqa: E402
from extract_all import ROOT, FFMPEG_DIR, MODEL, digest, save, stamp  # noqa: E402

OUTPUT = Path(__file__).resolve().parent / "artifacts" / "run-20261208"
OLD_ES2003A = PILOT / "artifacts" / "all-current-annotated-20261127" / "extractions" / "ES2003a"
RATE = 16000
SEED = 20261127
METHOD = ("AMI manual utterance intervals minus other-speaker overlaps; first 30 clean "
          "seconds/person/part; non-overlapping 10-second blocks; duration-weighted raw mean "
          "then L2 normalization")


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "extractions").mkdir(exist_ok=True)
    if (OUTPUT / "manifest.json").exists():
        raise SystemExit("Run output already exists; inspect it before re-running.")

    os.environ["PATH"] = str(FFMPEG_DIR) + os.pathsep + os.environ.get("PATH", "")
    os.environ.setdefault("HF_HOME", str(ROOT / ".idea-agent" / "hf-cache"))
    os.environ.setdefault("TORCH_HOME", str(ROOT / ".idea-agent" / "torch-cache"))
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ["PYANNOTE_METRICS_ENABLED"] = "0"
    if os.name == "nt":
        dll_directory = os.add_dll_directory(str(FFMPEG_DIR))

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(OUTPUT / "extract.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    logger = logging.getLogger("step1-extraction")

    from dotenv import dotenv_values
    import numpy as np
    import torch
    from omegaconf import ListConfig
    from omegaconf.base import ContainerMetadata, Metadata
    from omegaconf.nodes import AnyNode
    from pyannote.audio.core.model import Introspection
    from pyannote.audio.core.task import Problem, Resolution, Specifications
    from torch.torch_version import TorchVersion
    from whisperx.diarize import DiarizationPipeline

    torch.set_num_threads(4)
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    allowlist = [ListConfig, ContainerMetadata, Metadata, AnyNode, Introspection,
                 Problem, Resolution, Specifications, TorchVersion, Any, defaultdict, list, int, dict]
    sources = sorted((ROOT / "data" / "datasets").glob("AMI *.m4a"))
    annotation_path = ROOT / ".idea-agent" / "speaker-qa" / "annotations.zip"
    archive = zipfile.ZipFile(annotation_path)
    meetings = ElementTree.fromstring(archive.read("corpusResources/meetings.xml"))
    identities = {meeting.get("observation"): {speaker.get("nxt_agent"): speaker.get("global_name")
                  for speaker in meeting if speaker.tag == "speaker"} for meeting in meetings}
    versions = {name: importlib.metadata.version(name) for name in ("torch", "whisperx", "pyannote.audio")}
    manifest = {"started_at": stamp(), "pid": os.getpid(), "python": sys.executable,
                "python_version": sys.version, "versions": versions,
                "method": METHOD, "ground_truth_assistance": True, "diarization_executed": False,
                "model": MODEL, "torch_threads": 4, "embedding_batch_size": 8, "random_seed": SEED,
                "parts": ["enroll", "probe"],
                "reuses_es2003a": True, "excluded_sources": ["ES2003b", "ES2003c"],
                "script_sha256": digest(Path(__file__)),
                "helper_sha256": digest(Path(__file__).with_name("extract.py")),
                "original_script_sha256": digest(PILOT / "extract_annotated.py"),
                "annotations_sha256": digest(annotation_path),
                "input_sources": [
                    {"recording_code": p.stem.removeprefix("AMI "), "source_path": str(p), "source_sha256": digest(p)}
                    for p in sources], "inputs": [], "failures": []}
    state = {"pid": os.getpid(), "status": "loading_model", "total_recordings": len(sources),
             "completed_recordings": 0, "completed_parts": 0, "failures": []}

    def progress(**fields):
        state.update(fields, updated_at=stamp())
        save(OUTPUT / "extraction-progress.json", state)

    progress()
    save(OUTPUT / "manifest.json", manifest)
    loaded = time.monotonic()
    with torch.serialization.safe_globals(allowlist):
        pipeline = DiarizationPipeline(model_name=MODEL, device="cpu", token=os.environ.get("HF_TOKEN") or
                                       dotenv_values(ROOT / ".env", interpolate=False).get("HF_TOKEN"))
    embedding = pipeline.model._embedding
    if embedding.sample_rate != RATE:
        raise RuntimeError("Embedding sample rate differs from frozen 16 kHz preprocessing.")
    manifest["embedding_class"] = f"{type(embedding).__module__}.{type(embedding).__name__}"
    manifest["embedding_dimension"] = embedding.dimension
    ref = ROOT / ".idea-agent" / "hf-cache" / "hub" / "models--pyannote--speaker-diarization-community-1" / "refs" / "main"
    manifest["model_snapshot"] = ref.read_text().strip() if ref.exists() else None
    snapshot = manifest["model_snapshot"]
    save(OUTPUT / "manifest.json", manifest)
    logger.info("Embedding model loaded in %.2fs; %s, dimension=%s",
                time.monotonic() - loaded, type(embedding).__name__, embedding.dimension)

    for index, source in enumerate(sources):
        code = source.stem.removeprefix("AMI ")
        progress(status="decoding", recording_code=code, recording_index=index + 1)
        source_hash = manifest["input_sources"][index]["source_sha256"]
        try:
            decoded = subprocess.run([str(FFMPEG_DIR / "ffmpeg.exe"), "-nostdin", "-v", "error", "-i", str(source),
                                      "-f", "f32le", "-ac", "1", "-ar", str(RATE), "pipe:1"],
                                     capture_output=True, check=True, timeout=300)
        except Exception as error:
            detail = {"recording_code": code, "part": "decode", "type": type(error).__name__, "message": str(error)}
            logger.exception("FAILED decode %s", code)
            manifest["failures"].append(detail)
            state["failures"].append(detail)
            manifest["inputs"].append({"recording_code": code, "source_path": str(source),
                                       "source_sha256": source_hash, "parts": {"decode": {"status": "failed", "error": detail}}})
            save(OUTPUT / "manifest.json", manifest)
            continue
        audio = np.frombuffer(decoded.stdout, dtype="<f4").copy()
        pcm_hash = hashlib.sha256(audio.tobytes()).hexdigest()
        midpoint = len(audio) // 2
        parts = {"enroll": (0, max(0, midpoint - 5 * RATE)),
                 "probe": (min(len(audio), midpoint + 5 * RATE), len(audio))}

        reused = {}
        if code == "ES2003a":
            ok = True
            for part in ("enroll", "probe"):
                path = OLD_ES2003A / f"{part}.json"
                if not path.exists():
                    ok = False
                    break
                prior = json.loads(path.read_text(encoding="utf-8"))
                if (prior.get("source_sha256") != source_hash or prior.get("model") != MODEL
                        or prior.get("model_snapshot") != snapshot or prior.get("versions") != versions
                        or not prior.get("ground_truth_assistance")):
                    ok = False
                    break
                reused[part] = prior
            if ok:
                for part in ("enroll", "probe"):
                    target = OUTPUT / "extractions" / code / f"{part}.json"
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(OLD_ES2003A / f"{part}.json", target)
                entry = {"recording_code": code, "source_path": str(source), "source_sha256": source_hash,
                         "pcm_sha256": pcm_hash, "parts": {
                             part: {"status": "reused", "path": str(OUTPUT / "extractions" / code / f"{part}.json")}
                             for part in ("enroll", "probe")}}
                manifest["inputs"].append(entry)
                state["completed_recordings"] += 1
                state["completed_parts"] += 2
                progress(status="reused", recording_code=code)
                logger.info("REUSED ES2003a (provenance verified)")
                save(OUTPUT / "manifest.json", manifest)
                continue

        try:
            if code not in identities:
                raise RuntimeError(f"no meeting metadata for {code}")
            utterances = {}
            for agent in identities[code]:
                elements = ElementTree.fromstring(archive.read(f"segments/{code}.{agent}.segments.xml"))
                utterances[agent] = merge([[round(float(e.get("transcriber_start")) * RATE),
                                            round(float(e.get("transcriber_end")) * RATE)] for e in elements
                                           if e.get("transcriber_start") is not None and e.get("transcriber_end") is not None])
        except Exception as error:
            detail = {"recording_code": code, "part": "annotations", "type": type(error).__name__, "message": str(error)}
            logger.exception("FAILED annotations %s", code)
            manifest["failures"].append(detail)
            state["failures"].append(detail)
            manifest["inputs"].append({"recording_code": code, "source_path": str(source),
                                       "source_sha256": source_hash,
                                       "parts": {"annotations": {"status": "failed", "error": detail}}})
            save(OUTPUT / "manifest.json", manifest)
            continue

        entry = {"recording_code": code, "source_path": str(source), "source_sha256": source_hash,
                 "pcm_sha256": pcm_hash, "parts": {}}
        for part, (left, right) in parts.items():
            target = OUTPUT / "extractions" / code / f"{part}.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            started = time.monotonic()
            metadata, segments, blocks, owners, lengths = {}, {}, [], [], []
            for agent, person in sorted(identities[code].items()):
                own = clip(utterances[agent], left, right)
                others = merge([span for other, values in utterances.items() if other != agent
                                for span in clip(values, left, right)])
                clean = subtract(own, others)
                available = sum(b - a for a, b in clean)
                chosen = first_samples(clean, 30 * RATE)
                selected = sum(b - a for a, b in chosen)
                remainder = selected % (10 * RATE)
                discarded = remainder if remainder < 3 * RATE else 0
                used = selected - discarded
                chosen = first_samples(chosen, used)
                meta = {"global_id": person, "annotated_seconds": sum(b - a for a, b in own) / RATE,
                        "clean_available_seconds": available / RATE,
                        "overlap_removed_seconds": (sum(b - a for a, b in own) - available) / RATE,
                        "sampled_seconds": used / RATE,
                        "sampled_intervals_absolute": [[a / RATE, b / RATE] for a, b in chosen],
                        "discarded_short_tail_seconds": discarded / RATE, "block_count": 0,
                        "tail_padding_seconds": 0, "invalid_reason": None}
                metadata[agent] = meta
                segments[agent] = [{"start": (a - left) / RATE, "end": (b - left) / RATE, "speaker": agent}
                                   for a, b in chosen]
                if used < 3 * RATE:
                    meta["invalid_reason"] = "less_than_three_clean_seconds"
                    continue
                voice = np.concatenate([audio[a:b] for a, b in chosen])
                for start in range(0, len(voice), 10 * RATE):
                    block = voice[start:start + 10 * RATE]
                    if len(block) < 3 * RATE:
                        continue
                    lengths.append(len(block) / RATE)
                    owners.append(agent)
                    blocks.append(np.pad(block, (0, 10 * RATE - len(block))))
                    meta["block_count"] += 1
                    meta["tail_padding_seconds"] += (10 * RATE - len(block)) / RATE
            logger.info("START %s %s: %d blocks, %d people", code, part, len(blocks), len(metadata))
            vectors = defaultdict(list)
            weights = defaultdict(list)
            try:
                random.seed(SEED)
                np.random.seed(SEED)
                torch.manual_seed(SEED)
                for batch in range(0, len(blocks), 8):
                    waveforms = torch.from_numpy(np.stack(blocks[batch:batch + 8])[:, None, :])
                    with torch.inference_mode(), torch.serialization.safe_globals(allowlist):
                        values = embedding(waveforms)
                    for position, vector in enumerate(values):
                        owner = owners[batch + position]
                        if np.isfinite(vector).all() and np.linalg.norm(vector) > 0:
                            vectors[owner].append(vector.astype(np.float64))
                            weights[owner].append(lengths[batch + position])
                        else:
                            metadata[owner].setdefault("invalid_blocks", 0)
                            metadata[owner]["invalid_blocks"] += 1
                embeddings = {}
                for agent in metadata:
                    if not vectors[agent]:
                        embeddings[agent] = None
                        metadata[agent]["invalid_reason"] = metadata[agent]["invalid_reason"] or "all_blocks_invalid"
                        continue
                    vector = np.average(np.stack(vectors[agent]), axis=0, weights=weights[agent])
                    norm = np.linalg.norm(vector)
                    embeddings[agent] = (vector / norm).tolist() if math.isfinite(norm) and norm > 0 else None
                    metadata[agent]["valid_block_seconds"] = sum(weights[agent])
                    if embeddings[agent] is None:
                        metadata[agent]["invalid_reason"] = "invalid_pooled_vector"
                output = {"recording_code": code, "source_path": str(source), "source_sha256": source_hash,
                          "pcm_sha256": pcm_hash,
                          "part_pcm_sha256": hashlib.sha256(audio[left:right].tobytes()).hexdigest(),
                          "part": part, "offset_seconds": left / RATE, "duration_seconds": (right - left) / RATE,
                          "sample_rate": RATE, "model": MODEL, "model_snapshot": snapshot, "versions": versions,
                          "random_seed": SEED, "torch_threads": 4, "embedding_batch_size": 8,
                          "ground_truth_assistance": True, "method": METHOD,
                          "segments": [segment for rows in segments.values() for segment in rows],
                          "speaker_embeddings": embeddings, "oracle_speaker_metadata": metadata,
                          "elapsed_seconds": time.monotonic() - started, "completed_at": stamp()}
                save(target, output)
                entry["parts"][part] = {"status": "completed", "path": str(target),
                                        "speakers": len(embeddings),
                                        "valid_speakers": sum(v is not None for v in embeddings.values())}
                state["completed_parts"] += 1
                logger.info("DONE %s %s in %.2fs, %d/%d valid vectors", code, part,
                            output["elapsed_seconds"], entry["parts"][part]["valid_speakers"], len(embeddings))
            except Exception as error:
                detail = {"recording_code": code, "part": part, "type": type(error).__name__, "message": str(error)}
                logger.exception("FAILED %s %s", code, part)
                manifest["failures"].append(detail)
                state["failures"].append(detail)
                entry["parts"][part] = {"status": "failed", "error": detail}
        manifest["inputs"].append(entry)
        state["completed_recordings"] += 1
        progress(status="extracting", recording_code=code, completed_recordings=state["completed_recordings"])
        save(OUTPUT / "manifest.json", manifest)
    manifest["completed_at"] = stamp()
    save(OUTPUT / "manifest.json", manifest)
    progress(status="completed_with_failures" if state["failures"] else "completed")
    logger.info("BATCH DONE: %d recordings, %d parts, %d failures",
                state["completed_recordings"], state["completed_parts"], len(state["failures"]))


if __name__ == "__main__":
    main()
