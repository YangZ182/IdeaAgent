"""Synthetic, isolated regressions for people and historical context."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import app as service


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        for name, value in (("DATA_DIR", root), ("MEETING_DIR", root / "meetings"), ("DB_PATH", root / "db.sqlite3")):
            p = patch.object(service, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.legacy = root / "legacy"
        self.legacy.mkdir()
        p = patch.object(service.pipeline, "DATA_DIR", self.legacy)
        p.start()
        self.addCleanup(p.stop)
        service.pipeline.save_json(self.legacy / "speaker_calibration.json", {
            "model": service.pipeline.SPEAKER_MODEL, "validated": True, "min_similarity": 0.8, "min_margin": 0.15})
        self.store = service.memory_store()

    def meeting(self, vectors, content="Discuss pauses", status="draft"):
        meeting_id = service.create_meeting(content, "synthetic.m4a")
        folder = service.meeting_folder(meeting_id)
        chunks = [{"chunk_index": i, "speaker": label, "content": content,
                   "start_timestamp": i*3, "end_timestamp": i*3+2, "duration_seconds": 2, "events": []}
                  for i, label in enumerate(vectors)]
        service.pipeline.save_json(folder / "audio.json", {
            "speaker_embeddings": vectors, "segments": [{"text": c["content"], "start": c["start_timestamp"],
                "end": c["end_timestamp"], "speaker": c["speaker"]} for c in chunks]})
        service.pipeline.save_json(folder / "input.json", chunks)
        (folder / "report.md").write_text("# Synthetic report", encoding="utf-8")
        service.update_meeting(meeting_id, status, "synthetic")
        return meeting_id, chunks

    def note(self, meeting_id, chunks):
        plan = service.pipeline.ResearchPlan(stage="", tasks=[], meeting_note=chunks[0]["content"],
            memory_items=[{"kind": "decision", "text": "Synthetic decision", "evidence_ids": [0]}])
        self.store.save_memory(meeting_id, plan, chunks)

    def test_repeat_person_new_person_ambiguity_and_manual_override(self):
        first, chunks = self.meeting({"SPEAKER_00": [1, 0]})
        first_person = self.store.identify(first, chunks)[0]["person_id"]
        second, chunks2 = self.meeting({"SPEAKER_00": [0.99, 0.01]})
        self.assertEqual(self.store.identify(second, chunks2)[0]["person_id"], first_person)
        third, chunks3 = self.meeting({"SPEAKER_00": [0, 1]})
        other = self.store.identify(third, chunks3)[0]["person_id"]
        self.assertNotEqual(first_person, other)
        ambiguous, chunks4 = self.meeting({"SPEAKER_00": [1, 1]})
        # Lower threshold only for this synthetic ambiguity case.
        service.pipeline.save_json(self.legacy / "speaker_calibration.json", {
            "model": service.pipeline.SPEAKER_MODEL, "validated": True, "min_similarity": 0.5, "min_margin": 0.15})
        self.assertIsNone(self.store.identify(ambiguous, chunks4)[0]["person_id"])
        self.store.assign(second, "SPEAKER_00", other)
        self.assertEqual(self.store.identify(second, chunks2)[0]["person_id"], other)
        with service.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM voice_samples").fetchone()[0], 2)

    def test_conflicts_and_missing_embeddings_do_not_force_identity(self):
        first, chunks = self.meeting({"SPEAKER_00": [1, 0]})
        self.store.identify(first, chunks)
        second, chunks2 = self.meeting({"SPEAKER_00": [1, 0], "SPEAKER_01": [1, 0], "SPEAKER_02": []})
        rows = self.store.identify(second, chunks2)
        self.assertEqual([r["method"] for r in rows], ["conflict", "conflict", "unknown"])
        self.assertTrue(all(r["person_id"] is None for r in rows))

    def test_self_exclusion_shared_history_deduplication_and_staleness(self):
        first, chunks = self.meeting({"SELF": [1, 0, 0], "A": [0, 1, 0]})
        rows = self.store.identify(first, chunks)
        self_id = next(r["person_id"] for r in rows if r["label"] == "SELF")
        self.store.change_person(self_id, is_self=True)
        self.note(first, chunks)
        with service.connect() as db:
            db.execute("UPDATE meetings SET stale=0 WHERE id=?", (first,))
        unrelated, other_chunks = self.meeting({"SELF": [1, 0, 0], "B": [0, 0, 1]})
        self.store.identify(unrelated, other_chunks)
        self.note(unrelated, other_chunks)
        current, current_chunks = self.meeting({"SELF": [1, 0, 0], "A": [0, 1, 0]})
        self.store.identify(current, current_chunks)
        candidates = self.store.candidates(current)
        self.assertEqual([r["id"] for r in candidates], [first])
        self.store.save_context(current, candidates, [first])
        self.store.assign(first, "A", None)
        self.assertTrue(service.meeting_row(current)["stale"])
        self.assertEqual(self.store.candidates(current), [])

    def test_plan_limits_history_and_rejects_bad_memory_locators(self):
        _, chunks = self.meeting({"A": [1, 0]})
        candidates = [{"id": str(i), "summary": "Synthetic history"} for i in range(8)]
        with patch.object(service.pipeline, "complete", return_value={"stage": "", "tasks": [],
            "meeting_note": "Summary", "history_ids": ["bad", *[str(i) for i in range(8)]],
            "memory_items": [{"kind": "decision", "text": "Bad", "evidence_ids": [99]},
                             {"kind": "decision", "text": "Good", "evidence_ids": [0]}]}) as llm:
            plan = service.pipeline.plan_research(chunks, history=candidates, people=[])
        self.assertEqual(plan.history_ids, [str(i) for i in range(5)])
        self.assertEqual(len(plan.memory_items), 1)
        self.assertEqual(llm.call_args.args[1]["history_candidates"], candidates)

    def test_second_meeting_sends_history_to_planning_and_synthesis(self):
        first, chunks = self.meeting({"A": [1, 0]})
        self.store.identify(first, chunks)
        self.note(first, chunks)
        second, current = self.meeting({"A": [1, 0]}, status="processing")
        plan = service.pipeline.ResearchPlan(stage="", tasks=[], meeting_note="Next discussion", history_ids=[first])
        with patch.object(service.pipeline, "plan_research", return_value=plan) as planner, \
                patch.object(service.pipeline, "generate_result", return_value=False) as generate:
            service.analyze_meeting(second, current)
        self.assertEqual(planner.call_args.kwargs["history"][0]["id"], first)
        self.assertEqual(generate.call_args.kwargs["history"][0]["id"], first)
        self.assertEqual(service.meeting_row(second)["revision"], 1)

    def test_legacy_import_is_idempotent_and_preserves_sources(self):
        source_id, person_id = str(uuid4()), str(uuid4())
        folder = self.legacy / source_id
        folder.mkdir()
        (folder / "report.md").write_text("# Legacy", encoding="utf-8")
        service.pipeline.save_json(folder / "audio.json", {"segments": [
            {"text": "Original statement", "start": 0, "end": 2, "speaker": "SPEAKER_00"}]})
        service.pipeline.save_json(self.legacy / "speaker_library.json", {"contacts": {person_id: "A"}, "samples": [
            {"contact_id": person_id, "result_id": source_id, "label": "SPEAKER_00",
             "model": service.pipeline.SPEAKER_MODEL, "vector": [1, 0]}]})
        self.assertEqual(len(self.store.import_legacy()["imported"]), 1)
        self.assertEqual(self.store.import_legacy()["imported"], [])
        self.assertEqual((folder / "report.md").read_text(encoding="utf-8"), "# Legacy")
        self.assertEqual(len(service.list_meetings(None, None)), 1)
        self.assertEqual(self.store.speakers(source_id)[0]["person_id"], person_id)

    def test_merge_keeps_single_meeting_and_invalidates_reports(self):
        first, chunks = self.meeting({"A": [1, 0], "B": [0, 1]})
        rows = self.store.identify(first, chunks)
        source, target = [r["person_id"] for r in rows]
        self.store.change_person(source, merge_into=target)
        self.assertEqual(len(self.store.people()), 1)
        self.assertEqual(self.store.people()[0]["meeting_count"], 1)
        self.assertTrue(service.meeting_row(first)["stale"])

    def test_rename_keeps_reports_current_but_self_marker_invalidates(self):
        first, chunks = self.meeting({"A": [1, 0], "B": [0, 1]})
        person = next(r["person_id"] for r in self.store.identify(first, chunks) if r["label"] == "A")
        self.note(first, chunks)
        dependent, chunks2 = self.meeting({"A": [1, 0]})
        self.assertEqual(self.store.identify(dependent, chunks2)[0]["person_id"], person)
        self.store.save_context(dependent, [{"id": first, "version": 1}], [first])
        unrelated, chunks3 = self.meeting({"C": [0, 0, 1]})
        self.store.identify(unrelated, chunks3)
        with service.connect() as db:
            db.execute("UPDATE meetings SET stale=0")
        self.store.change_person(person, name="Renamed")
        self.assertFalse(service.meeting_row(first)["stale"])
        self.assertFalse(service.meeting_row(dependent)["stale"])
        self.store.change_person(person, is_self=True)
        self.assertTrue(service.meeting_row(first)["stale"])
        self.assertTrue(service.meeting_row(dependent)["stale"])
        self.assertFalse(service.meeting_row(unrelated)["stale"])


if __name__ == "__main__":
    unittest.main()
