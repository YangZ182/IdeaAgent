"""Local caption drafts. Full recordings and meeting analysis stay separate."""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
from pathlib import Path
from threading import Condition, Lock, Thread

import numpy as np
from fastapi import HTTPException, WebSocket, WebSocketDisconnect


MAX_RECORDING_BYTES = 100 * 1024 * 1024
SAMPLE_RATE = 16000
STEP_SAMPLES = 5 * SAMPLE_RATE
WINDOW_SAMPLES = 10 * SAMPLE_RATE
MAX_PENDING_SAMPLES = 30 * SAMPLE_RATE
BUFFER_SAMPLES = MAX_PENDING_SAMPLES + WINDOW_SAMPLES


def next_window(samples, total, processed):
    """Consume every five seconds in order, even while catching up after a slow decode."""
    end = min(total, processed + STEP_SAMPLES)
    start = max(0, end - WINDOW_SAMPLES)
    buffer_start = total - len(samples)
    if start < buffer_start:
        raise RuntimeError("同步转写缓冲不足，请结束后保存完整录音。")
    return start, end, samples[start - buffer_start:end - buffer_start].copy()


def merge_words(previous, incoming, offset):
    """Anchor the overlap to the same timed word before replacing its tail."""
    anchor = None
    for old_index, old in enumerate(previous):
        if not offset <= old["end"] <= offset + 2:
            continue
        for new_index, new in enumerate(incoming):
            if (old["text"].strip().casefold() == new["text"].strip().casefold()
                    and abs(old["end"] - new["end"]) < 0.75):
                anchor = old_index, new_index
    if anchor is not None:
        old_index, new_index = anchor
        return previous[:old_index + 1] + incoming[new_index + 1:]
    stable = [word for word in previous if word["end"] <= offset]
    boundary = stable[-1]["end"] if stable else offset
    return stable + [word for word in incoming if word["end"] > boundary + 0.01]


def caption_chunks(words):
    """Group timed words for display, retaining English spaces and Chinese text."""
    chunks = []
    for word in words:
        if (not chunks or word["start"] - chunks[-1]["end_timestamp"] > 1
                or word["end"] - chunks[-1]["start_timestamp"] > 5):
            chunks.append({"start_timestamp": round(word["start"], 3),
                           "end_timestamp": round(word["end"], 3), "content": word["text"]})
        else:
            chunks[-1]["content"] += word["text"]
            chunks[-1]["end_timestamp"] = round(word["end"], 3)
    for chunk in chunks:
        chunk["content"] = chunk["content"].strip()
    return [chunk for chunk in chunks if chunk["content"]]


class LiveSession:
    def __init__(self, manager, meeting_id, ffmpeg):
        self.manager, self.meeting_id = manager, meeting_id
        self.folder = manager.service.store.meeting_folder(meeting_id)
        self.condition = Condition()
        self.write_lock = Lock()
        self.stop_lock = Lock()
        self.samples = np.empty(0, dtype=np.float32)
        self.total = 0
        self.processed = 0
        self.ended = False
        self.stopped = False
        self.error = ""
        self.words = []
        self.chunks = []
        self.revision = 0
        self.received_bytes = 0
        self.started_at = time.monotonic()
        self.original = (self.folder / "live.webm").open("wb")
        try:
            self.decoder = subprocess.Popen(
                [ffmpeg, "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(SAMPLE_RATE),
                 "-f", "s16le", "pipe:1"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
        except Exception:
            self.original.close()
            raise
        self.reader = Thread(target=self._read_audio, daemon=True)
        self.worker = Thread(target=self._recognize, daemon=True)
        self.reader.start()
        self.worker.start()

    def fail(self, message):
        with self.condition:
            if not self.error:
                self.error = message
            self.condition.notify_all()

    def feed(self, data):
        with self.write_lock:
            if self.stopped or self.error:
                return
            if self.received_bytes + len(data) > MAX_RECORDING_BYTES:
                self.fail("录音达到 100 MB，请结束录音并保存。")
                return
            self.original.write(data)
            self.original.flush()
            self.received_bytes += len(data)
            try:
                self.decoder.stdin.write(data)
                self.decoder.stdin.flush()
            except (BrokenPipeError, OSError):
                self.fail("同步音频解码已中断，录音仍可在结束后保存。")

    def _read_audio(self):
        try:
            while data := self.decoder.stdout.read(3200):
                audio = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768
                with self.condition:
                    self.total += len(audio)
                    self.samples = np.concatenate((self.samples, audio))[-BUFFER_SAMPLES:]
                    if not self.error and self.total - self.processed > MAX_PENDING_SAMPLES:
                        self.manager.service.pipeline.logger.warning(
                            "Live caption backlog exceeded: decoded=%.2fs processed=%.2fs wall=%.2fs",
                            self.total / SAMPLE_RATE, self.processed / SAMPLE_RATE,
                            time.monotonic() - self.started_at,
                        )
                        self.fail("本机转写持续落后超过 30 秒，字幕已暂停；完整录音将在结束后保存。")
                    self.condition.notify_all()
            if self.decoder.wait() and not self.error:
                self.fail("同步音频解码失败，录音仍可在结束后保存。")
        except Exception:
            self.fail("同步音频读取失败，录音仍可在结束后保存。")
        finally:
            self.decoder.stdout.close()
            with self.condition:
                self.ended = True
                self.condition.notify_all()

    def _recognize(self):
        try:
            model = self.manager.model()
            while True:
                with self.condition:
                    self.condition.wait_for(lambda: self.error or self.ended
                                            or self.total - self.processed >= STEP_SAMPLES)
                    if self.error or (self.ended and self.total <= self.processed):
                        break
                    start, total, audio = next_window(self.samples, self.total, self.processed)
                offset = start / SAMPLE_RATE
                began = time.monotonic()
                segments, _ = model.transcribe(
                    audio, language="zh", beam_size=1, best_of=1, temperature=0,
                    word_timestamps=True, vad_filter=True, condition_on_previous_text=False,
                )
                words = []
                token_count = 0
                for segment in segments:
                    token_count += len(getattr(segment, "tokens", []))
                    for word in segment.words or []:
                        words.append({"start": offset + word.start, "end": offset + word.end,
                                      "text": word.word})
                self.words = merge_words(self.words, words, offset)
                chunks = caption_chunks(self.words)
                temporary = self.folder / "live_transcript.tmp"
                temporary.write_text(json.dumps(chunks, ensure_ascii=False), encoding="utf-8")
                temporary.replace(self.folder / "live_transcript.json")
                with self.condition:
                    self.processed = total
                    self.chunks = chunks
                    self.revision += 1
                    self.manager.service.pipeline.logger.info(
                        "Live caption window: start=%.2fs end=%.2fs elapsed=%.3fs tokens=%s pending=%.2fs",
                        offset, total / SAMPLE_RATE, time.monotonic() - began,
                        token_count, (self.total - self.processed) / SAMPLE_RATE,
                    )
        except Exception:
            self.manager.service.pipeline.logger.exception("Live transcription failed")
            self.fail("同步转写暂不可用，录音仍会继续，结束后可保存并手动处理。")

    def snapshot(self):
        with self.condition:
            return self.revision, list(self.chunks), self.error

    def stop(self):
        with self.stop_lock:
            with self.write_lock:
                if not self.stopped:
                    self.stopped = True
                    self.original.close()
                    try:
                        self.decoder.stdin.close()
                    except (BrokenPipeError, OSError):
                        pass
            self.reader.join(timeout=10)
            if self.reader.is_alive():
                self.decoder.kill()
                self.reader.join(timeout=5)
            self.worker.join(timeout=60)
            if self.worker.is_alive():
                raise RuntimeError("字幕收尾仍在进行，请稍后重试保存。")


class LiveTranscription:
    def __init__(self, service):
        self.service = service
        self.lock = Lock()
        self.finish_lock = Lock()
        self.active = None
        self.recording_id = None
        self.reserved = False
        self._model = None
        self._warmed = False

    def require_setup(self):
        ffmpeg = self.service.pipeline.find_ffmpeg()
        if not ffmpeg:
            raise HTTPException(503, "找不到 FFmpeg，无法开始同步转写。")
        cache = self.service.root / ".idea-agent" / "hf-cache" / "hub"
        if not list((cache / "models--Systran--faster-whisper-small" / "snapshots").glob("*/model.bin")):
            raise HTTPException(503, "本机缺少 small 转写模型，请先按 README 的同步转写说明准备模型缓存。")
        return ffmpeg

    def model(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(
                "small", device="cpu", compute_type="int8", cpu_threads=8, local_files_only=True,
                download_root=str(self.service.root / ".idea-agent" / "hf-cache" / "hub"),
            )
        return self._model

    def prepare(self):
        with self.lock:
            if self.reserved or not self.service.process_lock.acquire(blocking=False):
                raise HTTPException(409, "已有录音或会后处理正在进行，请完成后再开始。")
            self.reserved = True
        try:
            self.require_setup()
            try:
                model = self.model()
                if not self._warmed:
                    segments, _ = model.transcribe(
                        np.zeros(SAMPLE_RATE, dtype=np.float32), language="zh", beam_size=1,
                        temperature=0, word_timestamps=True, vad_filter=True,
                        condition_on_previous_text=False,
                    )
                    list(segments)
                    self._warmed = True
            except Exception:
                self.service.pipeline.logger.exception("Unable to prepare local caption model")
                raise HTTPException(503, "本地 small 转写模型加载失败，请检查模型缓存与本机环境。") from None
        except Exception:
            self.release()
            raise

    def reserve(self, meeting_id):
        with self.lock:
            self.recording_id = meeting_id

    def reserve_finish(self, meeting_id):
        with self.lock:
            if self.reserved:
                if self.recording_id != meeting_id:
                    raise HTTPException(409, "另一场录音正在进行，请结束后再保存本场。")
                return
            if not self.service.process_lock.acquire(blocking=False):
                raise HTTPException(409, "会后处理正在进行，请稍后重试保存。")
            self.reserved = True
            self.recording_id = meeting_id

    def shutdown(self):
        if self.recording_id is not None:
            self.stop(self.recording_id)
        self.release()

    def release(self):
        with self.lock:
            if self.reserved:
                self.recording_id = None
                self.reserved = False
                self.service.process_lock.release()

    def busy(self):
        with self.lock:
            return self.reserved

    def start(self, meeting_id):
        with self.lock:
            if self.active or not self.reserved or self.recording_id != meeting_id:
                raise HTTPException(409, "这场录音的同步会话已结束，请继续本地录音并在结束后保存。")
            session = LiveSession(self, meeting_id, self.require_setup())
            self.active = session
            return session

    def stop(self, meeting_id):
        with self.lock:
            session = self.active
        if session is None or session.meeting_id != meeting_id:
            return
        session.stop()
        with self.lock:
            if self.active is session:
                self.active = None

    async def websocket(self, websocket: WebSocket, meeting_id):
        await websocket.accept()
        session = None
        sender = None
        try:
            meeting = self.service.store.meeting(meeting_id)
            if meeting is None or meeting["status"] != "recording":
                raise HTTPException(409, "这场会议未处于录音状态。")
            session = self.start(meeting_id)

            async def send_updates():
                revision = -1
                while True:
                    current, chunks, error = session.snapshot()
                    if error:
                        await websocket.send_json({"type": "error", "message": error})
                        return
                    if current != revision:
                        await websocket.send_json({"type": "transcript", "chunks": chunks})
                        revision = current
                    await asyncio.sleep(0.25)

            sender = asyncio.create_task(send_updates())
            while True:
                event = await websocket.receive()
                if event["type"] == "websocket.disconnect":
                    break
                if event.get("bytes") is not None:
                    await asyncio.to_thread(session.feed, event["bytes"])
                elif event.get("text") is not None:
                    if json.loads(event["text"]).get("type") != "stop":
                        raise HTTPException(400, "无法识别录音操作。")
                    self.service.store.update_meeting(meeting_id, "finalizing", "正在保存录音…")
                    await asyncio.to_thread(self.stop, meeting_id)
                    await websocket.send_json({"type": "transcript", "chunks": session.snapshot()[1]})
                    break
        except (WebSocketDisconnect, RuntimeError):
            pass
        except (HTTPException, ValueError) as error:
            try:
                await websocket.send_json({"type": "error", "message": getattr(error, "detail", str(error))})
            except RuntimeError:
                pass
        finally:
            if sender:
                sender.cancel()
                try:
                    await sender
                except (asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
                    pass
            if session:
                await asyncio.to_thread(self.stop, meeting_id)
            try:
                await websocket.close()
            except RuntimeError:
                pass
