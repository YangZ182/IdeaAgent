import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import idea_agent as agent
from ideaagent.meetings.memory import MemoryStore
from ideaagent.meetings.organizer import OrganizerService, create_router
from ideaagent.meetings.store import MeetingStore
from ideaagent.models import ResearchPlan
from fastapi import FastAPI
from uuid import UUID
from ideaagent.meetings.organizer import PublishInput


class IdeaGraphWorkflowTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = MeetingStore(self.root / "runtime")
        self.pipeline = Mock(wraps=agent)
        self.pipeline.MAX_CLARIFICATION_QUESTIONS = 5
        self.pipeline.MAX_CLARIFICATION_ATTEMPTS = 3
        self.memory = MemoryStore(self.store, self.pipeline)
        self.service = OrganizerService(self.root, self.pipeline, self.store, self.memory)
        self.memory.identify = Mock(return_value=[])
        self.memory.candidates = Mock(return_value=[])
        self.chunks = [{"chunk_index": 0, "speaker": "A", "start_timestamp": "00:00:01",
                        "end_timestamp": "00:00:02", "content": "Consider the earlier constraint and testing method."}]
        self.current = self.store.create_meeting("Current", "current.wav", status="draft")
        self.pipeline.plan_research.return_value = ResearchPlan(stage="", tasks=[], meeting_note="Decision")

    def history(self, label, timestamp):
        meeting_id = self.store.create_meeting(label, "old.wav", status="draft")
        with self.store.connect() as db:
            db.execute("UPDATE meetings SET created_at=?,revision=1 WHERE id=?", (timestamp, meeting_id))
            db.execute("INSERT INTO meeting_memories VALUES (?,?,?,?)", (meeting_id, label, "[]", 1))
        self.service.cards.save(meeting_id, 1, {"status": "ready", "idea": label})
        return meeting_id

    def generate(self, folder, chunks, plan, **kwargs):
        agent.replace_json(folder / "report.json", {"report_markdown": "Saved report"})
        (folder / "report.md").write_text("Saved report", encoding="utf-8")
        kwargs["card_store"].save(folder.name, kwargs["report_revision"], {"status": "ready", "idea": "New proposal"})
        return False

    def test_ordered_graph_history_saved_and_feedback_is_idempotent(self):
        first = self.history("Old constraint", "2020-01-01")
        second = self.history("Test method", "2020-01-02")
        self.pipeline.plan_research.return_value.history_ids = [first]
        self.memory.candidates.return_value = [next(c for c in self.memory.graph_candidates(self.current, self.service.cards) if c["id"] == first)]
        self.pipeline.generate_result.side_effect = self.generate
        selection = {"selected_ids": [first, second], "seeds": [first], "paths": {second: [first, second]}, "scores": {}, "edges": []}
        with patch("ideaagent.meetings.organizer.retrieve", return_value=selection), patch("ideaagent.meetings.organizer.detect_intent", side_effect=RuntimeError("intent")), patch("ideaagent.meetings.organizer.detect_mentions", return_value=[]), patch.object(self.service.graph, "ensure_relations"):
            self.service.analyze(self.current, self.chunks)
            self.service.analyze(self.current, self.chunks)
        supplied = self.pipeline.generate_result.call_args.kwargs["history"]
        snapshot = agent.read_json(self.store.meeting_folder(self.current) / "history_context.json", {})
        self.assertEqual([c["id"] for c in supplied], [first, second])
        self.assertEqual(snapshot["selected_ids"], [first, second])
        self.assertEqual([c["source_id"] for c in self.memory.context(self.current)], [first, second])
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM idea_graph_feedback WHERE meeting_id=?", (self.current,)).fetchone()[0], 1)
        self.assertEqual(self.service.cards.load(self.current)["source_report_revision"], 2)
        self.assertEqual(self.service.meeting_detail(self.current)["report"]["idea"], "New proposal")
        self.store.update_meeting(self.current, "draft", "saved")
        self.store.publish_snapshot(self.current, {"idea": "New proposal"}, "Saved report", expected_revision=2)
        self.service.cards.save(self.current, 3, {"status": "ready", "idea": "Changed"})
        snapshot_path = self.store.meeting_folder(self.current) / "published/revisions/1/report.json"
        self.assertEqual(json.loads(snapshot_path.read_text(encoding="utf-8"))["idea"], "New proposal")

    def test_failed_report_does_not_submit_feedback(self):
        self.pipeline.generate_result.side_effect = RuntimeError("report failed")
        with patch.object(self.service.graph, "replace_feedback") as feedback:
            with self.assertRaisesRegex(RuntimeError, "report failed"):
                self.service.analyze(self.current, self.chunks)
            feedback.assert_not_called()
        self.assertEqual(self.store.meeting(self.current)["revision"], 0)

    def test_graph_failure_keeps_direct_history_and_partial_skips_feedback(self):
        first = self.history("Old idea", "2020-01-01")
        self.pipeline.plan_research.return_value.history_ids = [first]
        self.memory.candidates.return_value = self.memory.graph_candidates(self.current, self.service.cards)
        self.pipeline.generate_result.side_effect = lambda *args, **kwargs: (self.generate(*args, **kwargs) or True)
        with patch("ideaagent.meetings.organizer.retrieve", side_effect=RuntimeError("graph")), patch("ideaagent.meetings.organizer.detect_intent", return_value="neutral"), patch.object(self.service.graph, "ensure_relations"), patch.object(self.service.graph, "replace_feedback") as feedback:
            self.service.analyze(self.current, self.chunks)
            feedback.assert_not_called()
        self.assertEqual([c["id"] for c in self.pipeline.generate_result.call_args.kwargs["history"]], [first])

    def test_filtering_and_http_card_download_publication(self):
        old = self.history("Old idea", "2020-01-01")
        future = self.history("Future idea", "2099-01-01")
        stale = self.history("Stale idea", "2020-01-02")
        excluded = self.history("Excluded idea", "2020-01-03")
        with self.store.connect() as db:
            db.execute("UPDATE meetings SET stale=1 WHERE id=?", (stale,))
            db.execute("UPDATE meetings SET excluded_history=? WHERE id=?", (json.dumps([excluded]), self.current))
        self.assertEqual([c["id"] for c in self.memory.graph_candidates(self.current, self.service.cards)], [old])
        folder = self.store.meeting_folder(self.current)
        agent.replace_json(folder / "report.json", {"report_markdown": "Report"})
        self.service.cards.save(self.current, 0, {"status": "ready", "idea": "Independent card"})
        router = create_router(self.service)
        routes = {route.path: route.endpoint for route in router.routes}
        response = routes["/api/organizer/meetings/{meeting_id}/report.json"](UUID(self.current))
        self.assertEqual(json.loads(response.body)["idea"], "Independent card")
        published = routes["/api/organizer/meetings/{meeting_id}/publish"](UUID(self.current), PublishInput())
        self.assertEqual(published["draft_revision"], 0)
        self.service.cards.save(self.current, 1, {"status": "ready", "idea": "Changed card"})
        saved = agent.read_json(folder / "published/revisions/1/report.json", {})
        self.assertEqual(saved["idea"], "Independent card")

    def test_waiting_for_clarification_does_not_generate_or_reinforce(self):
        question = {"id": 1, "question": "Which constraint?", "reason": "Decision", "attempts": 0, "defaulted": False}
        with patch.object(self.service, "_new_questions", return_value=([question], [])), patch.object(self.service, "_write_provenance"), patch.object(self.service.graph, "replace_feedback") as feedback:
            status, _ = self.service.analyze(self.current, self.chunks)
        self.assertEqual(status, "waiting_user")
        self.pipeline.generate_result.assert_not_called()
        feedback.assert_not_called()

    def test_prefilter_bounds_judging_for_21_cards(self):
        from ideaagent.idea_graph.prefilter import rank_pairs
        cards = [{"meeting_id": f"card-{index:02d}", "idea": f"research proposal number {index}",
                  "content_hash": f"hash-{index}"} for index in range(21)]
        pairs = rank_pairs(cards, limit=8)
        self.assertLessEqual(len(pairs), 84)
        complete = Mock(return_value={"edges": []})
        self.service.graph.ensure_relations(cards, complete, pairs=pairs)
        self.assertLessEqual(complete.call_count, 84)
        self.assertEqual(complete.call_count, len(pairs))
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM idea_graph_pair_candidates").fetchone()[0], len(pairs))


if __name__ == "__main__":
    unittest.main()
