import asyncio
import json
import os
import tempfile
import unittest
from datetime import datetime
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile

from ideaagent.models import ClarificationAction
from ideaagent.meetings.organizer import MeetingTitleInput, OrganizerService, create_router
from ideaagent.meetings.store import MeetingStore
from ideaagent.meetings.memory import MemoryStore


class FakePipeline:
    RECORDING_EXTENSIONS = {".wav", ".mp3", ".m4a", ".webm", ".mp4", ".ogg"}
    MAX_CLARIFICATION_ATTEMPTS = 3
    SPEAKER_MODEL = "test-model"

    @staticmethod
    def read_json(path, default):
        return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).is_file() else default

    @staticmethod
    def unit_vector(value):
        return value


class OrganizerServiceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = MeetingStore(self.root / "runtime")
        self.pipeline = FakePipeline()
        self.memory = MemoryStore(self.store, self.pipeline)
        self.service = OrganizerService(self.root, self.pipeline, self.store, self.memory)

    def meeting_with_batch(self, title):
        meeting_id = self.store.create_meeting(title, "meeting.wav", status="waiting_user")
        batch = self.store.save_clarification_batch(meeting_id, [{
            "id": 1, "question": f"{title}?", "reason": "test", "attempts": 0, "defaulted": False,
        }])
        return meeting_id, batch

    def test_frontend_contract_routes_are_registered(self):
        paths = {route.path for route in create_router(self.service).routes}
        expected = {
            "/api/organizer/samples", "/api/organizer/samples/{filename}",
            "/api/organizer/meetings/{meeting_id}/report.md", "/api/organizer/people",
            "/api/organizer/meetings/{meeting_id}/speakers/refresh",
        }
        self.assertTrue(expected.issubset(paths))

    def test_personal_data_is_accessible_without_login_and_survives_reopening(self):
        async def request(app, path, body=None):
            events = []

            async def receive():
                return {"type": "http.request", "body": json.dumps(body).encode() if body else b""}

            async def send(event):
                events.append(event)

            await app({"type": "http", "method": "POST" if body else "GET", "path": path,
                       "query_string": b"", "headers": [(b"content-type", b"application/json")],
                       "scheme": "http", "http_version": "1.1"}, receive, send)
            status = next(event["status"] for event in events if event["type"] == "http.response.start")
            content = b"".join(event.get("body", b"") for event in events)
            return status, content

        meeting_id = self.store.create_meeting("Personal meeting", "meeting.wav", status="draft")
        folder = self.store.meeting_folder(meeting_id)
        (folder / "input.json").write_text("[]", encoding="utf-8")
        (folder / "report.md").write_text("# Saved report", encoding="utf-8")

        app = FastAPI()
        app.include_router(create_router(self.service))
        with patch.dict(os.environ, {}, clear=True):
            status, content = asyncio.run(request(app, "/api/organizer/people", {"name": "Personal user"}))
            self.assertEqual(status, 201)
            person_id = json.loads(content)["id"]

            store = MeetingStore(self.root / "runtime")
            reopened = OrganizerService(self.root, self.pipeline, store, MemoryStore(store, self.pipeline))
            app = FastAPI()
            app.include_router(create_router(reopened))
            for path, expected in (
                ("/api/organizer/people", person_id),
                ("/api/organizer/meetings", meeting_id),
                (f"/api/organizer/meetings/{meeting_id}", "# Saved report"),
                (f"/api/organizer/meetings/{meeting_id}/report.md", "# Saved report"),
            ):
                status, content = asyncio.run(request(app, path))
                self.assertEqual(status, 200, path)
                self.assertIn(expected, content.decode())

    def test_meeting_detail_exposes_clarification_batch(self):
        meeting_id, batch = self.meeting_with_batch("A")
        detail = self.service.meeting_detail(meeting_id)
        self.assertEqual(detail["clarification_batch_id"], batch["id"])

    def test_browser_recordings_use_same_storage_and_default_to_local_date_title(self):
        upload = next(route.endpoint for route in create_router(self.service).routes
                      if route.path == "/api/organizer/meetings" and "POST" in route.methods)
        for extension, title in (("webm", ""), ("mp4", "   "), ("ogg", "  自定义会议  ")):
            with self.subTest(extension=extension):
                tasks = BackgroundTasks()
                audio = UploadFile(BytesIO(b"browser recording bytes"), filename=f"recording.{extension}")
                with patch("ideaagent.meetings.organizer.datetime") as clock, \
                        patch.object(self.service, "require_processing_setup"):
                    clock.now.return_value.astimezone.return_value = datetime(2026, 11, 26, 14, 30)
                    result = upload(tasks, audio, title)
                meeting_id = result["meeting_id"]
                store = MeetingStore(self.root / "runtime")
                meeting = store.meeting(meeting_id)
                self.assertEqual(meeting["title"], "自定义会议" if title.strip() else "会议 2026-11-26 14:30:00")
                self.assertEqual(meeting["source_type"], "recording")
                path = store.meeting_folder(meeting_id) / f"upload.{extension}"
                self.assertEqual(path.read_bytes(), b"browser recording bytes")
                self.assertEqual(tasks.tasks[0].args, (meeting_id, path))

    def test_missing_processing_credentials_keeps_recording_for_retry(self):
        upload = next(route.endpoint for route in create_router(self.service).routes
                      if route.path == "/api/organizer/meetings" and "POST" in route.methods)
        tasks = BackgroundTasks()
        audio = UploadFile(BytesIO(b"saved before processing"), filename="recording.webm")
        with patch.dict(os.environ, {}, clear=True):
            result = upload(tasks, audio, "")
        meeting_id = result["meeting_id"]
        self.assertEqual((self.store.meeting_folder(meeting_id) / "upload.webm").read_bytes(), b"saved before processing")
        self.assertEqual(self.store.meeting(meeting_id)["status"], "retryable")
        self.assertIn("录音已保存", self.store.meeting(meeting_id)["message"])
        self.assertEqual(tasks.tasks, [])

    def test_sample_title_and_source_survive_reopening(self):
        upload = next(route.endpoint for route in create_router(self.service).routes
                      if route.path == "/api/organizer/meetings" and "POST" in route.methods)
        with patch.object(self.service, "require_processing_setup"):
            result = upload(BackgroundTasks(), UploadFile(BytesIO(b"sample"), filename="AMI IS1008a.m4a"), "", "sample")
        meeting = MeetingStore(self.root / "runtime").meeting(result["meeting_id"])
        self.assertEqual(meeting["title"], "AMI IS1008a")
        self.assertEqual(meeting["source_type"], "sample")
        with patch.object(self.service, "require_processing_setup"):
            imported = upload(BackgroundTasks(), UploadFile(BytesIO(b"audio"), filename="recording.webm"), "导入", "upload")
        self.assertEqual(self.store.meeting(imported["meeting_id"])["source_type"], "upload")

    def test_legacy_sources_restore_default_sample_names_and_preserve_renames(self):
        self.service.samples.mkdir(parents=True)
        (self.service.samples / "AMI IS1008a.m4a").touch()
        sample = self.store.create_meeting("会议 2026-12-01 17:08:15", "AMI IS1008a.m4a")
        custom = self.store.create_meeting("自定义名称", "AMI IS1008a.m4a")
        recording = self.store.create_meeting("会议 2026-12-01 20:31:18", "recording.webm")
        self.service.restore_meeting_sources()
        self.assertEqual(self.store.meeting(sample)["title"], "AMI IS1008a")
        self.assertEqual(self.store.meeting(custom)["title"], "自定义名称")
        self.assertEqual(self.store.meeting(recording)["source_type"], "recording")
        self.store.rename_meeting(sample, "会议 2026-12-02 12:00:00")
        self.service.restore_meeting_sources()
        self.assertEqual(self.store.meeting(sample)["title"], "会议 2026-12-02 12:00:00")

    def test_rename_persists_without_changing_processing_or_report(self):
        rename = next(route.endpoint for route in create_router(self.service).routes
                      if route.path == "/api/organizer/meetings/{meeting_id}" and "PATCH" in route.methods)
        meeting_id, _ = self.meeting_with_batch("原名称")
        folder = self.store.meeting_folder(meeting_id)
        (folder / "report.md").write_text("# 原报告", encoding="utf-8")
        before = self.store.meeting(meeting_id)
        result = rename(meeting_id, MeetingTitleInput(title="  新会议名称  "))
        self.assertEqual(result["title"], "新会议名称")
        reopened = MeetingStore(self.root / "runtime").meeting(meeting_id)
        for key in ("status", "revision", "stale", "original_name", "source_type"):
            self.assertEqual(reopened[key], before[key])
        self.assertEqual((folder / "report.md").read_text(encoding="utf-8"), "# 原报告")
        with self.assertRaises(HTTPException) as error:
            rename(meeting_id, MeetingTitleInput(title="   "))
        self.assertEqual(error.exception.status_code, 400)

    def test_clarification_targets_batch_when_two_meetings_are_pending(self):
        first_id, _ = self.meeting_with_batch("first")
        second_id, second = self.meeting_with_batch("second")
        self.service.open_batch(second["id"], second_id)
        updated = self.service.submit_batch(second["id"], ClarificationAction(action="later"),
                                            BackgroundTasks())
        self.assertIsNotNone(updated["clarification_batch_id"])
        self.assertEqual(self.store.pending_batch(first_id)["meeting_id"], first_id)
        self.assertEqual(self.store.pending_batch(second_id)["meeting_id"], second_id)

    def test_delete_removes_meeting_files_and_references_but_keeps_people_and_other_meetings(self):
        meeting_id, batch = self.meeting_with_batch("待删除")
        other_id, _ = self.meeting_with_batch("保留")
        person = self.memory.create_person("保留人物")
        folder = self.store.meeting_folder(meeting_id)
        (folder / "report.md").write_text("# test", encoding="utf-8")
        with self.store.connect() as db:
            db.execute("INSERT INTO meeting_speakers VALUES (?,?,?,?,?)", (meeting_id, "SPEAKER_00", person["id"], "manual", None))
            db.execute("INSERT INTO voice_samples VALUES (?,?,?,?,?,?)", (person["id"], meeting_id, "SPEAKER_00", "test", "[]", "manual"))
            db.execute("INSERT INTO meeting_memories VALUES (?,?,?,?)", (meeting_id, "summary", "[]", 1))
            db.execute("INSERT INTO context_uses VALUES (?,?,?,?)", (other_id, meeting_id, 1, 1))
            db.execute("INSERT INTO migration_sources VALUES (?,?,?,?,?)", ("test", "source", meeting_id, "hash", "date"))
        delete = next(route.endpoint for route in create_router(self.service).routes
                      if route.path == "/api/organizer/meetings/{meeting_id}" and "DELETE" in route.methods)
        self.assertEqual(delete(meeting_id), {"deleted": True})
        self.assertIsNone(MeetingStore(self.root / "runtime").meeting(meeting_id))
        self.assertFalse(folder.exists())
        self.assertIsNone(self.store.batch(batch["id"]))
        self.assertEqual(self.store.meeting(other_id)["stale"], 1)
        self.assertEqual(self.memory.people()[0]["id"], person["id"])
        self.assertEqual(self.memory.people()[0]["meeting_count"], 0)
        with self.store.connect() as db:
            for table in ("meeting_speakers", "voice_samples", "meeting_memories", "context_uses", "migration_sources"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0, table)
        with self.assertRaises(HTTPException) as missing:
            delete(meeting_id)
        self.assertEqual(missing.exception.status_code, 404)

    def test_delete_rejects_processing_meeting_without_changing_files(self):
        meeting_id = self.store.create_meeting("处理中", "recording.webm")
        folder = self.store.meeting_folder(meeting_id)
        (folder / "upload.webm").write_bytes(b"recording")
        with self.assertRaises(HTTPException) as active:
            self.service.delete_meeting(meeting_id)
        self.assertEqual(active.exception.status_code, 409)
        self.assertTrue((folder / "upload.webm").is_file())
        self.assertIsNotNone(self.store.meeting(meeting_id))

    def test_duplicate_question_answer_is_rejected(self):
        meeting_id, batch = self.meeting_with_batch("duplicate")
        self.service.open_batch(batch["id"], meeting_id)
        change = ClarificationAction(action="submit", answers=[
            {"id": 1, "answer": "one"}, {"id": 1, "answer": "two"},
        ])
        with self.assertRaises(HTTPException) as caught:
            self.service.submit_batch(batch["id"], change, BackgroundTasks())
        self.assertEqual(caught.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
