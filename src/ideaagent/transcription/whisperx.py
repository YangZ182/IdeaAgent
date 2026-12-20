"""Shared WhisperX command plumbing for the local service and the remote GPU worker.

The runner string is executed in a subprocess by ``runpy`` and keeps the pinned
WhisperX 3.8.6 pipeline identical on Windows (local) and Linux (cloud). Keeping
it here keeps local WhisperX command construction in one place.
invocation without importing the whole ``idea_agent`` service.
"""

from __future__ import annotations

import sys

# Executed in a subprocess; the string itself carries no imports at module load.
WHISPERX_RUNNER = """
import os
import runpy
import sys
from collections import defaultdict
from typing import Any

ffmpeg_bin = sys.argv.pop(1)
if os.name == "nt":
    dll = os.add_dll_directory(ffmpeg_bin)

from omegaconf import ListConfig
from omegaconf.base import ContainerMetadata, Metadata
from omegaconf.nodes import AnyNode
from pyannote.audio.core.model import Introspection
from pyannote.audio.core.task import Problem, Resolution, Specifications
from torch.serialization import safe_globals
from torch.torch_version import TorchVersion

# Keep weights-only loading enabled for the pinned upstream checkpoints.
with safe_globals([
    ListConfig, ContainerMetadata, Metadata, AnyNode, Introspection,
    Problem, Resolution, Specifications, TorchVersion, Any, defaultdict, list, int, dict,
]):
    runpy.run_module("whisperx", run_name="__main__", alter_sys=True)
"""


def whisperx_command(ffmpeg_bin, media, *, device="cpu", compute_type="int8", output_dir):
    """Build the pinned WhisperX CLI invocation shared by local and remote transcription."""
    return [
        sys.executable, "-c", WHISPERX_RUNNER, ffmpeg_bin, str(media),
        "--model", "small", "--device", device, "--compute_type", compute_type,
        "--batch_size", "4", "--diarize", "--speaker_embeddings",
        "--output_format", "json", "--output_dir", str(output_dir), "--verbose", "False",
    ]


import json


def load_transcript(path):
    transcript = json.loads(path.read_text(encoding="utf-8"))
    chunks = []
    for segment in transcript["segments"]:
        content = segment["text"].strip()
        if not content:
            continue
        start, end = segment["start"], segment["end"]
        chunks.append({
            "chunk_index": len(chunks), "content": content,
            "speaker": segment.get("speaker") or "未识别",
            "start_timestamp": start, "end_timestamp": end,
            "duration_seconds": end - start, "events": [],
        })
    if not chunks:
        raise RuntimeError("录音中没有识别到可用的发言。")
    return chunks

