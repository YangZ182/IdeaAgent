import asyncio
import json
import logging
import tempfile
import time
import unittest
from contextlib import nullcontext
from io import BytesIO
from pathlib import Path
from threading import Condition
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from fastapi import BackgroundTasks, HTTPException, UploadFile

from ideaagent.transcription.live import (
    BUFFER_SAMPLES, MAX_PENDING_SAMPLES, SAMPLE_RATE, LiveSession,
    caption_chunks, merge_words, next_window,
)
from ideaagent.meetings.organizer import OrganizerService, RecordingInput, create_router
from ideaagent.meetings.store import MeetingStore
from ideaagent.meetings.memory import MemoryStore


class LiveRecordingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = MeetingStore(self.root / "runtime")

        def read_json(path, default):
            return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default

        def replace_json(path, value):
            path.write_text(json.dumps(value), encoding="utf-8")

        self.pipeline = SimpleNamespace(
            logger=logging.getLogger("test-live"), find_ffmpeg=lambda: "ffmpeg",
            RECORDING_EXTENSIONS={".webm", ".mp4", ".ogg", ".wav", ".m4a", ".mp3"},
            read_json=read_json, replace_json=replace_json,
            run_command=Mock(side_effect=lambda args, _: Path(args[-1]).write_bytes(b"playable")),
            transcribe=Mock(return_value=[{"content": "正式转写"}]),
            save_json=replace_json, track_calls=lambda _: nullcontext(),
        )
        self.service = OrganizerService(self.root, self.pipeline, self.store, MemoryStore(self.store, self.pipeline))
        self.addCleanup(self.service.live.shutdown)
        self.routes = create_router(self.service).routes

    def endpoint(self, path):
        return next(route.endpoint for route in self.routes if route.path == path)

    def start(self):
        model = Mock()
        model.transcribe.return_value = ([], None)
        with patch.object(self.service.live, "require_setup", return_value="ffmpeg"), \
                patch.object(self.service.live, "model", return_value=model):
            result = self.endpoint("/api/organizer/recordings")(RecordingInput(title="  现场会议  "))
        return result["meeting_id"]

    def finish(self, meeting_id, content=b"whole browser recording"):
        return self.service.finish_recording(meeting_id, UploadFile(BytesIO(content), filename="recording.webm"))

    def test_start_and_finish_are_local_only_and_do_not_start_analysis(self):
        meeting_id = self.start()
        self.assertEqual(self.store.meeting(meeting_id)["title"], "现场会议")
        self.assertTrue(self.service.live.busy())
        with patch.object(self.service, "analyze") as analyze, \
                patch.object(self.service, "require_processing_setup") as require_setup:
            self.assertEqual(self.finish(meeting_id)["status"], "recorded")
        analyze.assert_not_called()
        require_setup.assert_not_called()
        self.pipeline.transcribe.assert_not_called()
        folder = self.store.meeting_folder(meeting_id)
        self.assertEqual((folder / "upload.webm").read_bytes(), b"whole browser recording")
        self.assertTrue((folder / "audio.m4a").is_file())
        self.assertFalse(any((folder / name).exists() for name in ["input.json", "audio.json", "report.md"]))
        self.assertFalse(self.service.live.busy())
        self.assertFalse(self.service.process_lock.locked())

    def test_reservation_blocks_second_start_and_other_processing_until_saved(self):
        meeting_id = self.start()
        with self.assertRaises(HTTPException) as caught:
            self.start()
        self.assertEqual(caught.exception.status_code, 409)
        self.service.live.stop(meeting_id)
        self.assertTrue(self.service.live.busy(), "disconnect must not release the recording reservation")
        other = self.store.create_meeting("other", "other.wav", status="recorded")
        with self.assertRaises(HTTPException) as caught:
            self.endpoint("/api/organizer/meetings/{meeting_id}/reanalyze")(other, BackgroundTasks())
        self.assertEqual(caught.exception.status_code, 409)
        self.finish(meeting_id)
        self.assertIsNotNone(self.start())

    def test_finish_is_idempotent_and_preserves_formal_artifacts(self):
        meeting_id = self.start()
        self.finish(meeting_id)
        folder = self.store.meeting_folder(meeting_id)
        (folder / "input.json").write_text("[]", encoding="utf-8")
        self.finish(meeting_id, b"different retry bytes")
        self.assertEqual((folder / "upload.webm").read_bytes(), b"whole browser recording")
        self.assertEqual((folder / "input.json").read_text(), "[]")
        self.assertEqual(self.pipeline.run_command.call_count, 1)

    def test_failed_save_retains_local_recording_slot_and_is_retryable(self):
        meeting_id = self.start()
        with patch.object(self.pipeline, "run_command", side_effect=RuntimeError("decoder failed")):
            with self.assertRaises(RuntimeError):
                self.finish(meeting_id)
        folder = self.store.meeting_folder(meeting_id)
        self.assertEqual(self.store.meeting(meeting_id)["status"], "retryable")
        self.assertFalse((folder / "recording_saved.json").exists())
        self.assertFalse((folder / "audio.m4a").exists())
        self.assertTrue(self.service.live.busy())
        self.assertEqual(self.finish(meeting_id)["status"], "recorded")

    def test_oversized_and_empty_final_blob_never_become_complete(self):
        meeting_id = self.start()
        for oversized in (False, True):
            with self.subTest(oversized=oversized):
                if oversized:
                    class OversizedReader:
                        calls = 0

                        def read(self, _):
                            self.calls += 1
                            return b"x" * (1024 * 1024) if self.calls <= 101 else b""

                    file = UploadFile(OversizedReader(), filename="recording.webm")
                else:
                    file = UploadFile(BytesIO(), filename="recording.webm")
                with self.assertRaises(HTTPException) as caught:
                    self.service.finish_recording(meeting_id, file)
                self.assertEqual(caught.exception.status_code, 400)
                self.assertFalse((self.store.meeting_folder(meeting_id) / "recording_saved.json").exists())

    def test_restart_recovery_and_complete_blob_restore_same_meeting(self):
        meeting_id = self.start()
        folder = self.store.meeting_folder(meeting_id)
        (folder / "live.webm").write_bytes(b"incomplete prefix")
        self.service.live.shutdown()
        self.assertEqual(self.store.recover_processing(), 1)
        self.assertEqual(self.store.meeting(meeting_id)["status"], "retryable")
        self.finish(meeting_id)
        self.assertEqual(len(self.store.list_meetings()), 1)
        self.assertFalse((folder / "live.webm").exists())
        self.assertEqual((folder / "upload.webm").read_bytes(), b"whole browser recording")

    def test_draft_is_visible_without_formal_transcript_and_never_reused_for_analysis(self):
        meeting_id = self.start()
        chunks = [{"start_timestamp": 0, "end_timestamp": 1, "content": "字幕初稿"}]
        folder = self.store.meeting_folder(meeting_id)
        (folder / "live_transcript.json").write_text(json.dumps(chunks), encoding="utf-8")
        detail = self.service.meeting_detail(meeting_id)
        self.assertEqual(detail["live_transcript"], chunks)
        self.assertIsNone(detail["transcript"])
        self.assertFalse(detail["audio_ready"])
        self.finish(meeting_id)
        tasks = BackgroundTasks()
        with patch.object(self.service, "require_processing_setup"):
            self.endpoint("/api/organizer/meetings/{meeting_id}/reanalyze")(meeting_id, tasks)
        self.assertFalse(tasks.tasks[0].kwargs["reuse_transcript"])
        with patch.object(self.service, "analyze", return_value=("draft", "done")) as analyze:
            tasks.tasks[0].func(*tasks.tasks[0].args, **tasks.tasks[0].kwargs)
        self.pipeline.transcribe.assert_called_once_with(folder, folder / "upload.webm")
        analyze.assert_called_once_with(meeting_id, [{"content": "正式转写"}])

    def test_missing_cache_does_not_create_a_meeting_or_hold_cpu_lock(self):
        with self.assertRaises(HTTPException) as caught:
            self.endpoint("/api/organizer/recordings")(RecordingInput())
        self.assertEqual(caught.exception.status_code, 503)
        self.assertEqual(self.store.list_meetings(), [])
        self.assertFalse(self.service.process_lock.locked())

    def test_model_load_failure_releases_reservation_before_recording_begins(self):
        with patch.object(self.service.live, "require_setup", return_value="ffmpeg"), \
                patch.object(self.service.live, "model", side_effect=RuntimeError("bad checkpoint")), \
                self.assertLogs("test-live", level="ERROR"):
            with self.assertRaises(HTTPException) as caught:
                self.endpoint("/api/organizer/recordings")(RecordingInput())
        self.assertEqual(caught.exception.status_code, 503)
        self.assertFalse(self.service.live.busy())
        self.assertFalse(self.service.process_lock.locked())
        self.assertEqual(self.store.list_meetings(), [])

    def test_final_encoding_keeps_other_cpu_work_excluded(self):
        meeting_id = self.start()

        def encode(args, _):
            self.assertTrue(self.service.live.busy())
            self.assertFalse(self.service.process_lock.acquire(blocking=False))
            Path(args[-1]).write_bytes(b"playable")

        self.pipeline.run_command.side_effect = encode
        self.finish(meeting_id)
        self.assertFalse(self.service.process_lock.locked())

    def test_websocket_stop_flushes_last_snapshot_without_analysis_or_marking_saved(self):
        meeting_id = self.start()
        chunks = [{"start_timestamp": 0, "end_timestamp": 1, "content": "尾句"}]
        session = Mock()
        session.snapshot.return_value = (1, chunks, "")
        messages = [{"type": "websocket.receive", "bytes": b"webm"},
                    {"type": "websocket.receive", "text": '{"type":"stop"}'}]
        sent = []

        class Socket:
            async def accept(self):
                pass

            async def receive(self):
                return messages.pop(0)

            async def send_json(self, message):
                sent.append(message)

            async def close(self):
                pass

        with patch.object(self.service.live, "start", return_value=session), \
                patch.object(self.service.live, "stop") as stop, \
                patch.object(self.service, "analyze") as analyze:
            asyncio.run(self.service.live.websocket(Socket(), meeting_id))
        session.feed.assert_called_once_with(b"webm")
        stop.assert_called_with(meeting_id)
        analyze.assert_not_called()
        self.assertEqual(sent[-1], {"type": "transcript", "chunks": chunks})
        self.assertEqual(self.store.meeting(meeting_id)["status"], "finalizing")
        self.assertFalse((self.store.meeting_folder(meeting_id) / "recording_saved.json").exists())

    def test_short_tail_is_transcribed_on_stop_with_bounded_audio(self):
        meeting_id = self.start()
        word = SimpleNamespace(start=2.5, end=3.8, word="最后一句")
        model = Mock()
        model.transcribe.return_value = ([SimpleNamespace(words=[word])], None)
        decoder = Mock(stdin=BytesIO(), stdout=BytesIO(np.zeros(4 * 16000, dtype="<i2").tobytes()))
        decoder.wait.return_value = 0
        with patch.object(self.service.live, "model", return_value=model), \
                patch.object(self.service.live, "require_setup", return_value="ffmpeg"), \
                patch("ideaagent.transcription.live.subprocess.Popen", return_value=decoder):
            session = self.service.live.start(meeting_id)
            self.service.live.stop(meeting_id)
        self.assertEqual(session.snapshot()[1][0]["content"], "最后一句")
        self.assertEqual(len(model.transcribe.call_args.args[0]), 4 * 16000)
        self.assertTrue(model.transcribe.call_args.kwargs["word_timestamps"])
        self.assertEqual(model.transcribe.call_args.kwargs["language"], "zh")
        self.assertEqual(self.service.meeting_detail(meeting_id)["live_transcript"][0]["end_timestamp"], 3.8)

    def test_overlap_anchor_keeps_a_cross_boundary_word_once_and_accepts_tail_revision(self):
        previous = [{"start": 3, "end": 4.8, "text": "讨论"},
                    {"start": 4.8, "end": 5.4, "text": " research"},
                    {"start": 5.4, "end": 6, "text": "旧尾句"}]
        incoming = [{"start": 5, "end": 5.5, "text": " research"},
                    {"start": 5.6, "end": 7, "text": "新尾句"}]
        merged = merge_words(previous, incoming, 5)
        self.assertEqual("".join(word["text"] for word in merged), "讨论 research新尾句")
        chunks = caption_chunks(merged)
        self.assertEqual(chunks[0]["start_timestamp"], 3)
        self.assertEqual(chunks[-1]["end_timestamp"], 7)

    def test_backlog_windows_consume_every_sample_in_order_after_a_slow_call(self):
        total = 24 * SAMPLE_RATE
        samples = np.arange(total, dtype=np.float32)
        processed = 0
        consumed = []
        while processed < total:
            start, end, window = next_window(samples, total, processed)
            consumed.extend(window[processed - start:].tolist())
            self.assertLessEqual(len(window), 10 * SAMPLE_RATE)
            processed = end
        np.testing.assert_array_equal(consumed, samples)
        self.assertEqual(processed, total)

    def test_bounded_buffer_keeps_context_for_oldest_allowed_pending_window(self):
        total = 100 * SAMPLE_RATE
        processed = total - MAX_PENDING_SAMPLES
        samples = np.arange(total - BUFFER_SAMPLES, total, dtype=np.float32)
        start, end, window = next_window(samples, total, processed)
        self.assertEqual(start, processed - 5 * SAMPLE_RATE)
        self.assertEqual(end, processed + 5 * SAMPLE_RATE)
        self.assertEqual(window[0], start)
        self.assertEqual(window[-1], end - 1)
        self.assertEqual(len(samples), BUFFER_SAMPLES)

    def test_sustained_backlog_still_pauses_without_unbounded_pcm_memory(self):
        session = LiveSession.__new__(LiveSession)
        session.condition = Condition()
        session.samples = np.empty(0, dtype=np.float32)
        session.total = session.processed = 0
        session.error = ""
        session.ended = False
        session.started_at = time.monotonic()
        session.manager = SimpleNamespace(service=self.service)
        session.decoder = Mock(stdout=BytesIO(np.zeros(42 * SAMPLE_RATE, dtype="<i2").tobytes()))
        session.decoder.wait.return_value = 0
        with self.assertLogs("test-live", level="WARNING") as logs:
            session._read_audio()
        self.assertEqual(len(logs.records), 1)
        self.assertIn("decoded=", logs.output[0])
        self.assertIn("30 秒", session.error)
        self.assertTrue(session.ended)
        self.assertEqual(session.total, 42 * SAMPLE_RATE)
        self.assertLessEqual(len(session.samples), BUFFER_SAMPLES)


if __name__ == "__main__":
    unittest.main()
