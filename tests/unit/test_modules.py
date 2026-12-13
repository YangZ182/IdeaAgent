import unittest
from pathlib import Path

from ideaagent.api.security import InvalidSharedToken, MissingSharedToken, validate_shared_token
from ideaagent.interaction.mobile import new_session, session_view, should_replace_session
from ideaagent.research.pipeline import emit_progress
from ideaagent.research.service import run_research_workflow


class Detector:
    last_result = {"activity": "still"}


class ModuleBoundaryTests(unittest.TestCase):
    def test_progress_is_explicit(self):
        events = []
        emit_progress(lambda phase, message: events.append((phase, message)), "running", "work")
        emit_progress(None, "running", "ignored")
        self.assertEqual(events, [("running", "work")])

    def test_shared_token_requires_configuration_and_exact_match(self):
        with self.assertRaises(MissingSharedToken):
            validate_shared_token(None, "")
        with self.assertRaises(InvalidSharedToken):
            validate_shared_token("secret", "wrong")
        validate_shared_token("secret", "secret")

    def test_mobile_session_helpers_keep_wire_shape(self):
        session = new_session("meeting", "batch", 10.0, Detector)
        view = session_view(session)
        self.assertEqual(view["result"], "meeting")
        self.assertEqual(view["last_seq"], -1)
        self.assertEqual(view["clarification_batch_id"], "batch")
        self.assertIsNone(view["expires_at"])
        self.assertFalse(should_replace_session(session, "meeting"))
        self.assertTrue(should_replace_session(session, "other"))

    def test_workflow_stops_before_retrieval_for_pending_questions(self):
        events = []
        plan = type("Plan", (), {"tasks": []})()
        run_research_workflow(
            Path("meeting"), [],
            clarification_state=lambda _: {"questions": []},
            user_answers=lambda _: {"answers": []},
            publish_status=lambda _, phase, message: events.append((phase, message)),
            plan_research=lambda *_: plan,
            collect_clarifications=lambda *_: ([{"id": 1}], [], True),
            save_json=lambda *_: None,
            finish_research=lambda *_: self.fail("retrieval must wait for the user"),
            max_questions=5,
        )
        self.assertEqual(events[-1][0], "waiting_user")


if __name__ == "__main__":
    unittest.main()
