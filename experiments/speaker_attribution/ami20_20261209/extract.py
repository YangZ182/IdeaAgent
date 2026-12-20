"""Save automatic diarization and independent half-recording speaker embeddings.

Run with the existing project .venv. No ASR, reference annotations, or personal
speaker database is used by extraction. Source recordings are read-only.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "artifacts"
BATCH = ROOT / "artifacts/transcripts/local/ami20-local-20261208-152422"
SPLIT = ROOT / "experiments/speaker-threshold-pilot/artifacts/all-current-20261127/evaluation_manifest.json"
FFMPEG = ROOT / ".tools/ffmpeg-7.1.1-full_build-shared/bin"
MODEL = "pyannote/speaker-diarization-community-1"
SEED = 20261209


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    protocol_path = OUT / "protocol.json"
    batch = json.loads((BATCH / "manifest.json").read_text(encoding="utf-8"))
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    protocol = {
        "batch_manifest": str(BATCH / "manifest.json"),
        "batch_manifest_sha256": digest(BATCH / "manifest.json"),
        "frozen_split": str(SPLIT), "frozen_split_sha256": digest(SPLIT),
        "partitions": split["partitions"], "extract_script_sha256": digest(Path(__file__)),
        "model": MODEL, "seed": SEED, "device": "cpu", "threads": 8,
        "embedding_batch_size": 8, "segmentation_batch_size": 4,
        "parts": ["full", "enroll", "probe"],
        "half_split": "first/second halves; exclude 5 seconds either side of midpoint; independent pipeline calls",
        "der": {"collar": 0.0, "skip_overlap": False, "uem": "actual decoded audio duration"},
        "reference": "AMI manual word annotations: w elements only; merge overlap/adjacency, never bridge silence; clip to audio",
        "reference_method_source": "https://github.com/pyannote/AMI-diarization-setup",
        "reference_archive_sha256": digest(ROOT / ".idea-agent/speaker-qa/annotations.zip"),
        "pair_scope": "within-meeting enroll x probe clusters; test figures use held-out identities",
        "threshold_policy": "development FAR <= 0.01, maximize recall, then choose highest threshold",
        "cluster_truth": "dominant word-overlap identity, minimum 2 speaker-seconds; keep mixed purity<0.8 clusters",
        "scope_limit": "same-session validation on 20 excerpts, not cross-meeting or an unseen-AMI benchmark",
    }
    if protocol_path.exists():
        if not args.resume:
            raise SystemExit("Output exists. Inspect it, then use --resume to reuse verified completed parts.")
        if json.loads(protocol_path.read_text(encoding="utf-8")) != protocol:
            raise SystemExit("Protocol/provenance changed; do not mix extraction runs.")
    else:
        save(protocol_path, protocol)
    for item in batch["items"]:
        if digest(ROOT / "data" / "datasets" / item["source"]) != item["sha256"]:
            raise ValueError(f"Input hash mismatch: {item['id']}")

    os.environ["PATH"] = str(FFMPEG) + os.pathsep + os.environ.get("PATH", "")
    os.environ["HF_HOME"] = str(ROOT / ".idea-agent/hf-cache")
    os.environ["TORCH_HOME"] = str(ROOT / ".idea-agent/torch-cache")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["PYANNOTE_METRICS_ENABLED"] = "0"
    dll_directory = os.add_dll_directory(str(FFMPEG))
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

    torch.set_num_threads(8)
    allowlist = [ListConfig, ContainerMetadata, Metadata, AnyNode, Introspection,
                 Problem, Resolution, Specifications, TorchVersion, Any, defaultdict, list, int, dict]
    token = os.environ.get("HF_TOKEN") or dotenv_values(ROOT / ".env", interpolate=False).get("HF_TOKEN")
    with torch.serialization.safe_globals(allowlist):
        pipeline = DiarizationPipeline(model_name=MODEL, token=token, device="cpu")
    pipeline.model.embedding_batch_size = 8
    pipeline.model.segmentation_batch_size = 4
    versions = {name: importlib.metadata.version(name) for name in ("torch", "whisperx", "pyannote.audio")}
    snapshot = (ROOT / ".idea-agent/hf-cache/hub/models--pyannote--speaker-diarization-community-1/refs/main").read_text().strip()
    state = {"pid": os.getpid(), "python": sys.executable, "started_at": now(),
             "status": "running", "versions": versions, "model_snapshot": snapshot,
             "total_parts": len(batch["items"]) * 3, "completed_parts": 0}

    def progress(**fields):
        state.update(fields, updated_at=now())
        save(OUT / "progress.json", state)

    progress()
    for item in sorted(batch["items"], key=lambda x: (x["duration_seconds"], x["id"])):
        code = item["id"]
        source = ROOT / "data" / "datasets" / item["source"]
        decoded = subprocess.run([str(FFMPEG / "ffmpeg.exe"), "-nostdin", "-v", "error", "-i", str(source),
                                  "-f", "f32le", "-ac", "1", "-ar", "16000", "pipe:1"],
                                 capture_output=True, check=True, timeout=300)
        audio = np.frombuffer(decoded.stdout, dtype="<f4").copy()
        middle = len(audio) // 2
        chunks = {"full": (0, len(audio)), "enroll": (0, middle - 5 * 16000),
                  "probe": (middle + 5 * 16000, len(audio))}
        folder = OUT / "extractions" / code
        folder.mkdir(parents=True, exist_ok=True)
        for part, (start, end) in chunks.items():
            target = folder / f"{part}.json"
            provenance = {"recording_code": code, "source_path": str(source),
                          "source_sha256": item["sha256"], "part": part,
                          "offset_seconds": start / 16000, "duration_seconds": (end-start) / 16000,
                          "sample_rate": 16000, "model": MODEL, "model_snapshot": snapshot,
                          "random_seed": SEED, "versions": versions,
                          "part_pcm_sha256": hashlib.sha256(audio[start:end].tobytes()).hexdigest()}
            if target.exists():
                previous = json.loads(target.read_text(encoding="utf-8"))
                if not all(previous.get(k) == v for k, v in provenance.items()):
                    raise ValueError(f"Cannot reuse mismatched extraction: {code}/{part}")
                state["completed_parts"] += 1
                progress()
                print(f"REUSED {code} {part}", flush=True)
                continue
            random.seed(SEED)
            np.random.seed(SEED)
            torch.manual_seed(SEED)
            started = time.monotonic()
            progress(meeting=code, part=part, percent=0, phase_started_at=now())
            print(f"START {code} {part} {provenance['duration_seconds']:.1f}s", flush=True)
            last_write = [0.0]

            def update(percent):
                if time.monotonic() - last_write[0] >= 10 or percent == 100:
                    progress(percent=float(percent), phase_elapsed_seconds=round(time.monotonic()-started, 2))
                    last_write[0] = time.monotonic()

            with torch.inference_mode(), torch.serialization.safe_globals(allowlist):
                segments, embeddings = pipeline(audio[start:end], return_embeddings=True, progress_callback=update)
            cleaned, invalid = {}, {}
            for label, values in (embeddings or {}).items():
                vector = np.asarray(values, dtype=float)
                if vector.ndim != 1 or len(vector) != 256 or not np.isfinite(vector).all() or np.linalg.norm(vector) == 0:
                    cleaned[label], invalid[label] = None, "invalid_or_zero_vector"
                else:
                    cleaned[label] = vector.tolist()
            records = [{"start": float(r.start), "end": float(r.end), "speaker": r.speaker}
                       for r in segments.itertuples()]
            save(target, {**provenance, "segments": records, "speaker_embeddings": cleaned,
                          "invalid_embeddings": invalid, "elapsed_seconds": round(time.monotonic()-started, 3),
                          "completed_at": now()})
            state["completed_parts"] += 1
            progress()
            print(f"DONE {code} {part} {len(cleaned)} speakers {time.monotonic()-started:.1f}s", flush=True)
    progress(status="complete", meeting=None, part=None, completed_at=now())


if __name__ == "__main__":
    main()
