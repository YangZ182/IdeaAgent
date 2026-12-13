import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ideaagent.meetings.store import MeetingStore, SessionSigner
from ideaagent.meetings.memory import MemoryStore


class FakePipeline:
    SPEAKER_MODEL = "test-model"

    @staticmethod
    def read_json(path, default):
        try:
            return json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return default

    @staticmethod
    def unit_vector(value):
        if not value:
            return None
        magnitude = sum(item * item for item in value) ** 0.5
        return [item / magnitude for item in value] if magnitude else None


class Plan:
    meeting_note = "本场摘要"
    memory_items = [{"kind": "decision", "text": "采用路线 A", "evidence_ids": [0]}]


class MeetingStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = MeetingStore(Path(self.temp.name) / "runtime")
        self.memory = MemoryStore(self.store, FakePipeline)
        (self.store.data_dir.parent / "speaker_calibration.json").write_text(json.dumps({
            "model": FakePipeline.SPEAKER_MODEL, "validated": True,
            "min_similarity": 0.8, "min_margin": 0.1}), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def meeting(self, name="Meeting"):
        return self.store.create_meeting(name, "sample.m4a")

    def test_processing_claim_and_clarification_batch_are_idempotent(self):
        meeting_id = self.meeting()
        token = self.store.claim_processing(meeting_id, ("processing",))
        self.assertIsNotNone(token)
        self.assertIsNone(self.store.claim_processing(meeting_id, ("processing",)))
        self.assertTrue(self.store.release_processing(meeting_id, token, "draft", "ready"))

        questions = [{"id": 1, "question": "选择哪个场景？"}]
        first = self.store.save_clarification_batch(meeting_id, questions)
        second = self.store.save_clarification_batch(meeting_id, questions)
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(self.store.open_batch(first["id"])["state"], "open")
        self.assertTrue(self.store.close_batch(first["id"], [{"id": 1, "answer": "团队场景"}]))
        self.assertFalse(self.store.close_batch(first["id"], [{"id": 1, "answer": "重复"}]))

    def test_batches_are_scoped_by_meeting_and_continue_atomically(self):
        first, second = self.meeting("First"), self.meeting("Second")
        first_batch = self.store.save_clarification_batch(first, [{
            "id": 1, "question": "First?", "attempts": 0}])
        second_batch = self.store.save_clarification_batch(second, [{
            "id": 1, "question": "Second?", "attempts": 0}])
        opened_first = self.store.open_batch(first_batch["id"], first)
        opened_second = self.store.open_batch(second_batch["id"], second)
        self.assertEqual(opened_first["questions"][0]["attempts"], 1)
        self.assertEqual(self.store.open_batch(first_batch["id"], first)["questions"][0]["attempts"], 1)
        self.assertIsNone(self.store.open_batch(first_batch["id"], second))
        with self.assertRaises(ValueError):
            self.store.submit_batch(first_batch["id"], first, [{"id": 9, "answer": "wrong"}],
                                    action="submit", max_attempts=3)
        self.assertEqual(self.store.batch(first_batch["id"], first)["state"], "open")
        self.assertIsNone(self.store.submit_batch(first_batch["id"], second, [],
                                                  action="later", max_attempts=3))

        result = self.store.submit_batch(second_batch["id"], second, [{"id": 1, "answer": "yes"}],
                                         action="submit", max_attempts=3)
        self.assertTrue(result["ready"])
        self.assertEqual(self.store.meeting(second)["status"], "ready")
        continued = self.store.submit_batch(first_batch["id"], first, [],
                                            action="later", max_attempts=3)
        self.assertFalse(continued["ready"])
        self.assertEqual(continued["next_batch"]["meeting_id"], first)
        self.assertEqual(self.store.pending_batch(first)["id"], continued["next_batch"]["id"])

    def test_grants_sessions_and_immutable_publication(self):
        meeting_id = self.meeting()
        self.store.update_meeting(meeting_id, "draft", "ready")
        grant = self.store.create_grant(meeting_id, "Reader")
        stored = self.store.authenticate_grant(grant["access_code"])
        self.assertNotEqual(stored["code_hash"], grant["access_code"])
        self.assertIsNone(self.store.active_grant(grant["id"], meeting_id))
        published = self.store.publish_snapshot(meeting_id, {"markdown": "# Report"}, "# Report")
        self.assertEqual(published["revision"], 1)
        self.assertEqual(self.store.meeting(meeting_id)["revision"], 0)
        payload = json.loads(self.store.published_file(meeting_id, "report.json").read_text(encoding="utf-8"))
        self.assertEqual(payload["published_at"], published["published_at"])
        self.assertEqual(payload["snapshot_revision"], 1)
        self.assertIsNotNone(self.store.active_grant(grant["id"], meeting_id))
        self.assertEqual(self.store.published_file(meeting_id, "report.md").read_text(encoding="utf-8"), "# Report")
        self.assertTrue(self.store.revoke_grant(grant["id"]))
        self.assertIsNone(self.store.active_grant(grant["id"], meeting_id))

        signer = SessionSigner("test-secret")
        token = signer.make({"role": "participant", "meeting_id": meeting_id}, timedelta(minutes=1))
        self.assertEqual(signer.read(token)["meeting_id"], meeting_id)
        self.assertIsNone(signer.read(token + "changed"))

    def test_publish_revision_check_expiry_and_interrupted_recovery(self):
        meeting_id = self.meeting()
        self.store.update_meeting(meeting_id, "draft", "ready")
        with self.store.connect() as db:
            db.execute("UPDATE meetings SET revision=4 WHERE id=?", (meeting_id,))
        with self.assertRaisesRegex(ValueError, "revision"):
            self.store.publish_snapshot(meeting_id, {}, "# Report", expected_revision=3)
        self.assertFalse((self.store.meeting_folder(meeting_id) / "published" / "revisions").exists())
        published = self.store.publish_snapshot(meeting_id, {}, "# Report", expected_revision=4)
        self.assertEqual(published["draft_revision"], 4)
        self.assertEqual(self.store.meeting(meeting_id)["revision"], 4)

        future = datetime.now(timezone.utc) + timedelta(hours=1)
        grant = self.store.create_grant(meeting_id, "Reader", expires_at=future.replace(tzinfo=None))
        self.assertIn("+00:00", self.store.authenticate_grant(grant["access_code"])["expires_at"])
        with self.assertRaises(ValueError):
            self.store.create_grant(meeting_id, "Expired", expires_at="2000-01-01T00:00:00")
        with self.store.connect() as db:
            db.execute("UPDATE meetings SET status='processing',processing_token='dead' WHERE id=?", (meeting_id,))
        self.assertEqual(self.store.recover_processing(), 1)
        recovered = self.store.meeting(meeting_id)
        self.assertEqual(recovered["status"], "retryable")
        self.assertIsNone(recovered["processing_token"])

    def test_people_voice_history_and_refresh_preserve_manual_assignment(self):
        first = self.meeting("First")
        first_folder = self.store.meeting_folder(first)
        (first_folder / "audio.json").write_text(json.dumps({
            "speaker_embeddings": {"A": [1, 0], "B": [0, 1]}}), encoding="utf-8")
        chunks = [{"chunk_index": 0, "speaker": "A", "content": "采用路线 A",
                   "start_timestamp": 1, "end_timestamp": 2},
                  {"chunk_index": 1, "speaker": "B", "content": "同意",
                   "start_timestamp": 3, "end_timestamp": 4}]
        speakers = self.memory.identify(first, chunks)
        person = speakers[0]["person_id"]
        automatic_person = speakers[1]["person_id"]
        self.memory.assign(first, "A", person)
        self.memory.identify(first, chunks, refresh=True)
        self.assertEqual(next(row for row in self.memory.speakers(first) if row["label"] == "A")["method"], "manual")
        refreshed_b = next(row for row in self.memory.speakers(first) if row["label"] == "B")
        self.assertNotEqual(refreshed_b["person_id"], automatic_person)
        self.assertTrue(self.store.meeting(first)["stale"])
        self.memory.save_memory(first, Plan(), chunks)
        with self.store.connect() as db:
            db.execute("UPDATE meetings SET status='draft',stale=0 WHERE id=?", (first,))

        second = self.meeting("Second")
        (self.store.meeting_folder(second) / "audio.json").write_text(json.dumps({
            "speaker_embeddings": {"A": [1, 0]}}), encoding="utf-8")
        self.memory.identify(second, [chunks[0]])
        candidates = self.memory.candidates(second)
        self.assertEqual([row["id"] for row in candidates], [first])
        self.memory.save_context(second, candidates, [first])
        self.memory.change_person(person, is_self=True)
        self.assertTrue(self.store.meeting(second)["stale"])


if __name__ == "__main__":
    unittest.main()
