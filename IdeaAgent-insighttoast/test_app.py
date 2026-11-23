import json
import os
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
import uvicorn


TEST_DATA = tempfile.TemporaryDirectory()
os.environ["INSIGHTTOAST_DATA_DIR"] = TEST_DATA.name
os.environ["INSIGHTTOAST_ORGANIZER_PASSWORD"] = "organizer-test-password"
os.environ["INSIGHTTOAST_SESSION_SECRET"] = "test-session-secret"

import app as service  # noqa: E402


def sample_chunks():
    source_id = "11111111-1111-4111-8111-111111111111"
    insight_id = "22222222-2222-4222-8222-222222222222"
    topic_id = "33333333-3333-4333-8333-333333333333"
    return [
        {
            "chunk_index": 0,
            "content": "Shareable quote.",
            "speaker": "SPEAKER_00",
            "start_timestamp": 2,
            "end_timestamp": 4,
            "duration_seconds": 2,
            "events": [{
                "event": "insight_generated",
                "data": {"insight": {
                    "id": insight_id,
                    "type": "text",
                    "title": "Evidence card",
                    "content": f"Finding [{source_id}]",
                    "created_at": "2026-11-17T00:00:00+00:00",
                    "thread": {"thread_id": insight_id, "topic_id": topic_id, "insight_ids": [insight_id]},
                    "cited_documents": [{"document_id": source_id, "source_url": "https://example.org/source"}],
                }},
            }],
        },
        {
            "chunk_index": 1,
            "content": "Organizer-only transcript detail.",
            "speaker": "SPEAKER_01",
            "start_timestamp": 5,
            "end_timestamp": 7,
            "duration_seconds": 2,
            "events": [],
        },
    ]


class InsightToastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.server = uvicorn.Server(uvicorn.Config(
            service.app, host="127.0.0.1", port=cls.port, log_level="error", access_log=False
        ))
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                requests.get(cls.base + "/api/organizer/meetings", timeout=0.5)
                break
            except requests.RequestException:
                time.sleep(0.05)
        else:
            raise RuntimeError("test server did not start")

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        TEST_DATA.cleanup()

    def setUp(self):
        if service.DB_PATH.exists():
            service.DB_PATH.unlink()
        service.MEETING_DIR.mkdir(parents=True, exist_ok=True)
        for folder in service.MEETING_DIR.iterdir():
            if folder.is_dir():
                import shutil
                shutil.rmtree(folder)

    def seed_draft(self, title):
        meeting_id = service.create_meeting(title, "public-sample.m4a")
        folder = service.meeting_folder(meeting_id)
        service.pipeline.save_json(folder / "input.json", sample_chunks())
        (folder / "report.md").write_text("# Complete report\n\nPublished body.\n", encoding="utf-8")
        (folder / "audio.m4a").write_bytes(b"audio")
        service.update_meeting(meeting_id, "draft", "ready")
        return meeting_id

    def organizer(self):
        session = requests.Session()
        response = session.post(
            self.base + "/api/organizer/login",
            json={"password": "organizer-test-password"},
            timeout=3,
        )
        self.assertEqual(response.status_code, 200, response.text)
        return session

    def test_batch_wrapper_writes_only_to_the_new_private_folder(self):
        meeting_id = service.create_meeting("Batch", "sample.m4a")
        folder = service.meeting_folder(meeting_id)
        upload = folder / "upload.m4a"
        upload.write_bytes(b"sample")
        chunks = sample_chunks()

        def generate(target, generated_chunks, plan, history=None):
            self.assertEqual(target, folder)
            self.assertEqual(generated_chunks, chunks)
            service.pipeline.save_json(target / "input.json", generated_chunks)
            (target / "report.md").write_text("# Report\n", encoding="utf-8")
            return False

        with patch.object(service.pipeline, "transcribe", return_value=chunks) as transcribe, \
                patch.object(service.pipeline, "plan_research", return_value=service.pipeline.ResearchPlan(stage="", tasks=[])), \
                patch.object(service.pipeline, "generate_result", side_effect=generate):
            service.process_meeting(meeting_id, upload)

        transcribe.assert_called_once_with(folder, upload)
        self.assertEqual(service.meeting_row(meeting_id)["status"], "draft")
        self.assertTrue(str(folder).startswith(str(service.MEETING_DIR)))
        self.assertNotEqual(service.MEETING_DIR.resolve(), service.pipeline.DATA_DIR.resolve())

    def test_publish_access_cross_meeting_download_and_revoke(self):
        organizer = self.organizer()
        self.assertEqual(requests.get(self.base + "/api/organizer/meetings", timeout=3).status_code, 401)

        first = self.seed_draft("First meeting")
        second = self.seed_draft("Second meeting")
        draft_grant = organizer.post(
            self.base + f"/api/organizer/meetings/{first}/grants",
            json={"participant_name": "Draft reader"},
            timeout=3,
        ).json()
        draft_reader = requests.Session()
        self.assertEqual(draft_reader.post(
            self.base + "/api/participant/login",
            json={"access_code": draft_grant["access_code"]},
            timeout=3,
        ).status_code, 200)
        self.assertEqual(draft_reader.get(
            self.base + f"/api/participant/meetings/{first}/report", timeout=3
        ).status_code, 403)

        for meeting_id in (first, second):
            response = organizer.post(
                self.base + f"/api/organizer/meetings/{meeting_id}/publish", timeout=3
            )
            self.assertEqual(response.status_code, 200, response.text)

        first_grant = organizer.post(
            self.base + f"/api/organizer/meetings/{first}/grants",
            json={"participant_name": "First reader"},
            timeout=3,
        ).json()
        second_grant = organizer.post(
            self.base + f"/api/organizer/meetings/{second}/grants",
            json={"participant_name": "Second reader"},
            timeout=3,
        ).json()
        self.assertNotEqual(first_grant["access_code"], second_grant["access_code"])

        reader = requests.Session()
        self.assertEqual(reader.post(
            self.base + "/api/participant/login",
            json={"access_code": first_grant["access_code"]},
            timeout=3,
        ).status_code, 200)
        report = reader.get(self.base + f"/api/participant/meetings/{first}/report", timeout=3)
        self.assertEqual(report.status_code, 200, report.text)
        payload = report.json()
        self.assertEqual(payload["title"], "First meeting")
        self.assertIn("Shareable quote.", json.dumps(payload))
        self.assertNotIn("Organizer-only transcript detail.", json.dumps(payload))

        self.assertEqual(reader.get(
            self.base + f"/api/participant/meetings/{second}/report", timeout=3
        ).status_code, 403)
        self.assertEqual(requests.get(
            self.base + f"/api/participant/meetings/{first}/report.md", timeout=3
        ).status_code, 401)
        self.assertEqual(reader.get(
            self.base + f"/api/organizer/meetings/{first}/audio", timeout=3
        ).status_code, 401)
        self.assertEqual(reader.get(
            self.base + f"/api/organizer/meetings/{first}/transcript", timeout=3
        ).status_code, 401)

        with service.connect() as db:
            stored = db.execute("SELECT code_hash FROM grants WHERE id = ?", (first_grant["id"],)).fetchone()
        self.assertNotEqual(stored["code_hash"], first_grant["access_code"])

        revoke = organizer.post(
            self.base + f"/api/organizer/grants/{first_grant['id']}/revoke", timeout=3
        )
        self.assertEqual(revoke.status_code, 200, revoke.text)
        self.assertEqual(reader.get(
            self.base + f"/api/participant/meetings/{first}/report", timeout=3
        ).status_code, 403)
        self.assertEqual(reader.get(
            self.base + f"/api/participant/meetings/{first}/report.md", timeout=3
        ).status_code, 403)

        other_reader = requests.Session()
        self.assertEqual(other_reader.post(
            self.base + "/api/participant/login",
            json={"access_code": second_grant["access_code"]},
            timeout=3,
        ).status_code, 200)
        self.assertEqual(other_reader.get(
            self.base + f"/api/participant/meetings/{second}/report", timeout=3
        ).status_code, 200)

    def test_history_review_stale_publication_and_private_people_endpoints(self):
        organizer = self.organizer()
        first, second = self.seed_draft("Source"), self.seed_draft("History report")
        store = service.memory_store()
        store.save_context(second, [{"id": first, "version": 1}], [first])
        publish = self.base + f"/api/organizer/meetings/{second}/publish"
        self.assertEqual(organizer.post(publish, timeout=3).status_code, 409)
        self.assertEqual(organizer.post(publish, json={"acknowledge_history": True}, timeout=3).status_code, 200)
        grant = organizer.post(self.base + f"/api/organizer/meetings/{second}/grants",
                               json={"participant_name": "reader"}, timeout=3).json()
        reader = requests.Session()
        reader.post(self.base + "/api/participant/login", json={"access_code": grant["access_code"]}, timeout=3)
        for endpoint in ("people", "import/preview", f"meetings/{first}"):
            self.assertEqual(reader.get(self.base + "/api/organizer/" + endpoint, timeout=3).status_code, 401)
        with service.connect() as db:
            store.invalidate(db, [first])
        self.assertEqual(organizer.post(publish, json={"acknowledge_history": True}, timeout=3).status_code, 409)
        self.assertEqual(reader.get(self.base + f"/api/participant/meetings/{second}/report", timeout=3).status_code, 200)
        organizer.post(self.base + f"/api/organizer/meetings/{second}/unpublish", timeout=3)
        self.assertEqual(reader.get(self.base + f"/api/participant/meetings/{second}/report", timeout=3).status_code, 403)

    def test_clarification_batches_are_idempotent_and_resume_without_global_pointer(self):
        organizer = self.organizer()
        meeting_id = self.seed_draft("Question")
        folder = service.meeting_folder(meeting_id)
        service.pipeline.save_json(folder / "draft_plan.json", {"plan": None, "open_ids": [], "questions": [
            {"id": 1, "question": "Which scenario?", "reason": "Sets the search scope", "attempts": 0, "defaulted": False}]})
        service.update_meeting(meeting_id, "waiting_user", "pending")
        url = self.base + f"/api/organizer/meetings/{meeting_id}/clarifications"
        self.assertEqual(organizer.post(url, json={"action": "submit", "answers": [{"id": 1, "answer": "team"}]}, timeout=3).status_code, 409)
        organizer.post(url, json={"action": "open"}, timeout=3)
        organizer.post(url, json={"action": "open"}, timeout=3)
        self.assertEqual(service.pipeline.clarification_state(folder)["questions"][0]["attempts"], 1)
        with patch.object(service, "reanalyze_meeting") as resume:
            response = organizer.post(url, json={"action": "submit", "answers": [{"id": 1, "answer": "team"}]}, timeout=3)
            self.assertEqual(response.status_code, 200)
            deadline = time.monotonic() + 2
            while not resume.called and time.monotonic() < deadline:
                time.sleep(0.01)
            resume.assert_called_once_with(meeting_id)
        self.assertEqual(service.pipeline.user_answers(folder)["answers"][0]["answer"], "team")


if __name__ == "__main__":
    unittest.main()
