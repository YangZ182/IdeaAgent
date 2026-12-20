"""Extract local AMI speaker embeddings with the installed WhisperX pipeline.

Input recordings and production databases are read-only. Output segments use
times relative to each part; offset_seconds maps them to the source recording.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import logging
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import threading
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
OUTPUT = Path(__file__).resolve().parent / "artifacts" / "all-current-20261127"
FFMPEG_DIR = ROOT / ".tools" / "ffmpeg-7.1.1-full_build-shared" / "bin"
MODEL = "pyannote/speaker-diarization-community-1"


def stamp():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def valid_embeddings(embeddings):
    cleaned, invalid = {}, {}
    for label, vector in (embeddings or {}).items():
        if not vector or not all(math.isfinite(value) for value in vector):
            cleaned[label] = None
            invalid[label] = "non_finite_or_empty"
        else:
            cleaned[label] = vector
            if not math.hypot(*vector):
                invalid[label] = "zero_norm"
    return cleaned, invalid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true", help="Reuse completed matching outputs after an interrupted run.")
    parser.add_argument("--parts", default="full,enroll,probe", help="Comma-separated parts to extract.")
    parser.add_argument("--benchmark-seconds", type=int, default=0, help="Time one bounded clip, then exit without formal extraction outputs.")
    parser.add_argument("--embedding-batch-size", type=int, default=8)
    parser.add_argument("--segmentation-batch-size", type=int, default=4)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    parts = args.parts.split(",")
    if any(part not in {"full", "enroll", "probe"} for part in parts):
        raise SystemExit("parts must be full,enroll,probe")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "extractions").mkdir(exist_ok=True)
    if (OUTPUT / "manifest.json").exists() and not args.resume and not args.benchmark_seconds:
        raise SystemExit("Run output already exists; inspect it and explicitly use --resume if intended.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(OUTPUT / "extract.log", encoding="utf-8"), logging.StreamHandler()])
    logger = logging.getLogger("speaker-extraction")
    os.environ["PATH"] = str(FFMPEG_DIR) + os.pathsep + os.environ.get("PATH", "")
    os.environ.setdefault("HF_HOME", str(ROOT / ".idea-agent" / "hf-cache"))
    os.environ.setdefault("TORCH_HOME", str(ROOT / ".idea-agent" / "torch-cache"))
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ["PYANNOTE_METRICS_ENABLED"] = "0"
    if os.name == "nt":
        dll_directory = os.add_dll_directory(str(FFMPEG_DIR))
    from dotenv import dotenv_values
    token = os.environ.get("HF_TOKEN") or dotenv_values(ROOT / ".env", interpolate=False).get("HF_TOKEN")
    import numpy as np
    import torch
    from omegaconf import ListConfig
    from omegaconf.base import ContainerMetadata, Metadata
    from omegaconf.nodes import AnyNode
    from pyannote.audio.core.model import Introspection
    from pyannote.audio.core.task import Problem, Resolution, Specifications
    from torch.torch_version import TorchVersion
    from whisperx.diarize import DiarizationPipeline

    torch.set_num_threads(args.threads)
    random.seed(20261127)
    np.random.seed(20261127)
    torch.manual_seed(20261127)
    allowlist = [ListConfig, ContainerMetadata, Metadata, AnyNode, Introspection,
                 Problem, Resolution, Specifications, TorchVersion, Any, defaultdict, list, int, dict]
    inputs = sorted((ROOT / "data" / "datasets").glob("AMI *.m4a"))
    inputs += [ROOT / ".idea-agent" / "speaker-qa" / f"{code}.wav" for code in ("ES2003b", "ES2003c")]
    inputs = [path for path in inputs if path.is_file()]
    manifest = {"started_at": stamp(), "pid": os.getpid(), "python": sys.executable,
                "python_version": sys.version, "model": MODEL,
                "versions": {name: importlib.metadata.version(name) for name in ("torch", "whisperx", "pyannote.audio")},
                "device": "cpu", "torch_threads": torch.get_num_threads(), "parts": parts,
                "random_seed": 20261127,
                "embedding_batch_size": args.embedding_batch_size,
                "segmentation_batch_size": args.segmentation_batch_size,
                "split_policy": "first/second halves with a 10-second source gap; full embeddings are not evaluation references",
                "script_sha256": digest(Path(__file__)), "inputs": [], "failures": []}
    manifest["input_sources"] = [{"recording_code": path.stem.removeprefix("AMI "), "source_path": str(path),
                                  "source_sha256": digest(path)} for path in inputs]
    previous = json.loads((OUTPUT / "manifest.json").read_text(encoding="utf-8")) if args.resume else None
    if previous:
        manifest["original_started_at"] = previous.get("original_started_at", previous["started_at"])
        manifest["failures"] = previous.get("failures", [])
    state = {"pid": os.getpid(), "started_at": stamp(), "total_recordings": len(inputs),
             "completed_recordings": 0, "completed_parts": 0, "status": "loading_model", "failures": []}

    def progress(**fields):
        state.update(fields, updated_at=stamp())
        save(OUTPUT / "extraction-progress.json", state)

    if not args.benchmark_seconds:
        progress()
        save(OUTPUT / "manifest.json", manifest)
    model_start = time.monotonic()
    with torch.serialization.safe_globals(allowlist):
        pipeline = DiarizationPipeline(model_name=MODEL, token=token, device="cpu")
    pipeline.model.embedding_batch_size = args.embedding_batch_size
    pipeline.model.segmentation_batch_size = args.segmentation_batch_size
    logger.info("Model loaded in %.1f seconds", time.monotonic() - model_start)
    model_snapshot = ROOT / ".idea-agent" / "hf-cache" / "hub" / "models--pyannote--speaker-diarization-community-1" / "refs" / "main"
    manifest["model_snapshot"] = model_snapshot.read_text().strip() if model_snapshot.exists() else None
    pipeline_source = Path(sys.modules[DiarizationPipeline.__module__].__file__)
    manifest["diarization_wrapper_sha256"] = digest(pipeline_source)
    if args.benchmark_seconds:
        decoded = subprocess.run([str(FFMPEG_DIR / "ffmpeg.exe"), "-nostdin", "-v", "error", "-i", str(inputs[0]),
                                  "-t", str(args.benchmark_seconds), "-f", "f32le", "-ac", "1", "-ar", "16000", "pipe:1"],
                                 capture_output=True, check=True, timeout=60)
        audio = np.frombuffer(decoded.stdout, dtype="<f4").copy()
        started = time.monotonic()
        with torch.inference_mode(), torch.serialization.safe_globals(allowlist):
            segments, embeddings = pipeline(audio, return_embeddings=True)
        embeddings, invalid = valid_embeddings(embeddings)
        elapsed = time.monotonic() - started
        benchmark = {"status": "completed", "recording_code": inputs[0].stem.removeprefix("AMI "),
                     "duration_seconds": len(audio)/16000, "elapsed_seconds": elapsed,
                     "embedding_batch_size": args.embedding_batch_size,
                     "segmentation_batch_size": args.segmentation_batch_size, "torch_threads": args.threads,
                     "segments": len(segments), "embedding_shapes": {k:len(v) if v is not None else None for k,v in (embeddings or {}).items()},
                     "invalid_embeddings": invalid,
                     "speaker_embeddings": embeddings, "completed_at": stamp()}
        benchmark_dir = OUTPUT / "timing-batched"
        benchmark_dir.mkdir(exist_ok=True)
        save(benchmark_dir / f"benchmark-b{args.embedding_batch_size}-s{args.segmentation_batch_size}-t{args.threads}.json", benchmark)
        logger.info("BENCHMARK DONE: %.1fs audio in %.2fs, %d speakers", len(audio)/16000, elapsed, len(embeddings or {}))
        return
    batch_start = time.monotonic()
    for index, source in enumerate(inputs):
        code = source.stem.removeprefix("AMI ")
        progress(status="decoding", recording_code=code, recording_index=index + 1, part=None, percent=0)
        source_hash = digest(source)
        decoded = subprocess.run([str(FFMPEG_DIR / "ffmpeg.exe"), "-nostdin", "-v", "error", "-i", str(source),
                                  "-f", "f32le", "-ac", "1", "-ar", "16000", "pipe:1"],
                                 capture_output=True, check=True, timeout=300)
        audio = np.frombuffer(decoded.stdout, dtype="<f4").copy()
        duration = len(audio) / 16000
        pcm_hash = hashlib.sha256(audio.tobytes()).hexdigest()
        middle = len(audio) // 2
        chunks = {"full": (0, len(audio)), "enroll": (0, max(0, middle - 5 * 16000)),
                  "probe": (min(len(audio), middle + 5 * 16000), len(audio))}
        entry = {"recording_code": code, "source_path": str(source), "source_sha256": source_hash,
                 "pcm_sha256": pcm_hash, "sample_rate": 16000, "duration_seconds": duration, "parts": {}}
        for part in parts:
            start, end = chunks[part]
            (OUTPUT / "extractions" / code).mkdir(exist_ok=True)
            target = OUTPUT / "extractions" / code / f"{part}.json"
            if target.exists() and args.resume:
                saved = json.loads(target.read_text(encoding="utf-8"))
                if saved.get("source_sha256") == source_hash and saved.get("part") == part:
                    entry["parts"][part] = {"path": str(target), "status": "reused", "elapsed_seconds": saved["elapsed_seconds"]}
                    state["completed_parts"] += 1
                    continue
                raise RuntimeError(f"Existing output provenance mismatch: {target.name}")
            progress(status="extracting", part=part, percent=0, phase_started_at=stamp())
            stage_start = time.monotonic()
            logger.info("START %s %s %.2fs source %.2f..%.2f", code, part, (end-start)/16000, start/16000, end/16000)

            def timed_out():
                logger.error("HARD TIMEOUT after 3600s: %s %s", code, part)
                progress(status="timeout", timed_out_recording=code, timed_out_part=part)
                os._exit(124)

            timer = threading.Timer(3600, timed_out)
            timer.daemon = True
            timer.start()
            last_report = [0.0]

            def update(value):
                if time.monotonic() - last_report[0] >= 10 or value >= 100:
                    progress(percent=round(float(value), 2), phase_elapsed_seconds=round(time.monotonic()-stage_start, 2))
                    last_report[0] = time.monotonic()

            try:
                random.seed(20261127)
                np.random.seed(20261127)
                torch.manual_seed(20261127)
                with torch.inference_mode(), torch.serialization.safe_globals(allowlist):
                    segments, embeddings = pipeline(audio[start:end], return_embeddings=True, progress_callback=update)
                embeddings, invalid = valid_embeddings(embeddings)
                elapsed = time.monotonic() - stage_start
                output = {"recording_code": code, "source_path": str(source), "source_sha256": source_hash,
                          "pcm_sha256": pcm_hash, "part_pcm_sha256": hashlib.sha256(audio[start:end].tobytes()).hexdigest(),
                          "part": part, "offset_seconds": start / 16000, "duration_seconds": (end-start) / 16000,
                          "sample_rate": 16000, "model": MODEL, "model_snapshot": manifest["model_snapshot"],
                          "random_seed": 20261127, "embedding_batch_size": args.embedding_batch_size,
                          "segmentation_batch_size": args.segmentation_batch_size, "torch_threads": args.threads,
                          "versions": manifest["versions"], "segments": [
                              {"start": float(row.start), "end": float(row.end), "speaker": row.speaker}
                              for row in segments.itertuples()], "speaker_embeddings": embeddings or {},
                          "elapsed_seconds": round(elapsed, 3), "completed_at": stamp()}
                output["invalid_embeddings"] = invalid
                save(target, output)
                entry["parts"][part] = {"path": str(target), "status": "completed", "elapsed_seconds": elapsed,
                                        "speakers": len(embeddings or {})}
                state["completed_parts"] += 1
                logger.info("DONE %s %s %.1fs, %s embeddings", code, part, elapsed, len(embeddings or {}))
            except Exception as error:
                detail = {"recording_code": code, "part": part, "type": type(error).__name__, "message": str(error)}
                logger.exception("FAILED %s %s", code, part)
                manifest["failures"].append(detail)
                state["failures"].append(detail)
                entry["parts"][part] = {"status": "failed", "error": detail}
            finally:
                timer.cancel()
            save(OUTPUT / "manifest.json", {**manifest, "inputs": [*manifest["inputs"], entry]})
        manifest["inputs"].append(entry)
        state["completed_recordings"] += 1
        progress(batch_elapsed_seconds=round(time.monotonic()-batch_start, 2))
        save(OUTPUT / "manifest.json", manifest)
    manifest["completed_at"] = stamp()
    manifest["batch_elapsed_seconds"] = round(time.monotonic() - batch_start, 3)
    save(OUTPUT / "manifest.json", manifest)
    progress(status="completed_with_failures" if state["failures"] else "completed")
    logger.info("BATCH DONE: %d recordings, %d parts, %d failures", len(inputs), state["completed_parts"], len(state["failures"]))


if __name__ == "__main__":
    main()
