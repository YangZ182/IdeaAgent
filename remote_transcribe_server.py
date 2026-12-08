"""Standalone WhisperX GPU transcription worker for IdeaAgent (路线 B).

Run this on a Linux GPU instance. The local IdeaAgent service uploads an
already-normalized M4A to ``POST /transcribe`` and receives the full WhisperX
JSON back — including ``segments`` and ``speaker_embeddings`` — so the existing
cross-meeting speaker matching keeps working unchanged.

Environment (set before starting, or via the Dockerfile):
    HF_TOKEN                  Hugging Face token with access to the gated
                              pyannote ``speaker-diarization-community-1`` model.
    REMOTE_TRANSCRIBE_TOKEN   Optional shared bearer token. When set, requests
                              must send ``Authorization: Bearer <token>``.
    HF_HOME / TORCH_HOME      Optional persistent cache locations for weights.

Start (listens on 0.0.0.0:8001 by default; override with HOST and PORT env vars):
    python remote_transcribe_server.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from threading import Lock

import uvicorn
from fastapi import FastAPI, Header, HTTPException, UploadFile

from ideaagent.whisperx import whisperx_command

app = FastAPI(title="IdeaAgent remote transcription worker")

MAX_UPLOAD = 100 * 1024 * 1024
TRANSCRIBE_TIMEOUT = 3600
work_lock = Lock()


def find_ffmpeg():
    return shutil.which("ffmpeg")


def require_token(authorization: str | None) -> None:
    expected = os.environ.get("REMOTE_TRANSCRIBE_TOKEN", "").strip()
    if not expected:
        return
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if supplied != expected:
        raise HTTPException(401, "远程转写令牌无效。")


@app.get("/health")
def health():
    return {"ok": True, "ffmpeg": bool(find_ffmpeg())}


@app.post("/transcribe")
def transcribe(file: UploadFile, authorization: str | None = Header(default=None)):
    require_token(authorization)
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        raise HTTPException(503, "远程服务找不到 FFmpeg，请安装后重启。")
    suffix = Path(file.filename or "audio.m4a").suffix.lower() or ".m4a"
    with work_lock, tempfile.TemporaryDirectory(prefix="whisperx-worker-") as work:
        work = Path(work)
        media = work / f"audio{suffix}"
        output_dir = work / "out"
        output_dir.mkdir()
        total = 0
        with media.open("wb") as target:
            while data := file.file.read(1024 * 1024):
                total += len(data)
                if total > MAX_UPLOAD:
                    raise HTTPException(400, "请选择不超过 100 MB 的录音。")
                target.write(data)
        if total == 0:
            raise HTTPException(400, "请选择非空录音。")
        ffmpeg_bin = str(Path(ffmpeg).parent)
        env = dict(os.environ, PATH=ffmpeg_bin + os.pathsep + os.environ.get("PATH", ""))
        try:
            result = subprocess.run(
                whisperx_command(ffmpeg_bin, media, device="cuda", compute_type="float16", output_dir=output_dir),
                capture_output=True, timeout=TRANSCRIBE_TIMEOUT, check=False, env=env,
            )
        except subprocess.TimeoutExpired:
            raise HTTPException(504, "远程转写超时。") from None
        if result.returncode:
            detail = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
            raise HTTPException(500, "远程转写失败：" + "\n".join(detail[-8:]))
        transcript = output_dir / "audio.json"
        if not transcript.is_file():
            raise HTTPException(500, "远程转写未生成结果文件。")
        payload = json.loads(transcript.read_text(encoding="utf-8"))
        return payload


if __name__ == "__main__":
    uvicorn.run(app, host=os.environ.get("HOST", "0.0.0.0"), port=int(os.environ.get("PORT", "8001")))
