import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import numpy as np
from fastapi import BackgroundTasks, HTTPException, Request

import idea_agent as agent
from ideaagent.interaction.har_runtime import TinyMLHarModel, WalkingStillDetector, prepare_model_input


def mobile_request(token="test-token"):
    return Request({
        "type": "http",
        "method": "POST",
        "path": "/",
        "headers": [(b"x-physio-token", token.encode())],
    })


class SequenceModel:
    def __init__(self, outputs):
        self.outputs = iter(outputs)

    def predict(self, _window):
        activity = next(self.outputs)
        return np.asarray([0.9, 0.03, 0.02, 0.02, 0.02, 0.01], dtype=np.float32) \
            if activity == "walking" else np.asarray([0.02, 0.02, 0.01, 0.9, 0.03, 0.02], dtype=np.float32)


class TriggerDetector:
    def __init__(self):
        self.last_result = None

    def add(self, _timestamp, _acceleration):
        self.last_result = {
            "activity": "still", "walking_probability": 0.01, "still_probability": 0.99,
            "walking_windows": 0, "still_windows": 5, "walking_seen": True, "triggered": True,
        }
        return self.last_result

    def reset(self):
        self.last_result = None


class TinyMLHarTests(unittest.TestCase):
    def test_upstream_axis_major_layout_is_preserved(self):
        values = np.column_stack([np.arange(128), np.arange(1000, 1128), np.arange(2000, 2128)])
        prepared = prepare_model_input(values)
        flattened = prepared.reshape(-1)
        np.testing.assert_array_equal(flattened[:128], values[:, 0])
        np.testing.assert_array_equal(flattened[128:256], values[:, 1])
        np.testing.assert_array_equal(flattened[256:], values[:, 2])

    def test_pinned_model_loads_and_returns_six_probabilities(self):
        model = TinyMLHarModel(Path("models/tinyml-har/gesture_model.tflite"))
        probabilities = model.predict(np.zeros((128, 3), dtype=np.float32))
        self.assertEqual(probabilities.shape, (6,))
        self.assertAlmostEqual(float(probabilities.sum()), 1.0, places=4)

    def test_three_walking_then_five_still_windows_trigger_once(self):
        model = SequenceModel(["walking"] * 3 + ["still"] * 5)
        detector = WalkingStillDetector(model)
        results = []
        for index in range(128 + 20 * 7):
            result = detector.add(index * 20, (0.0, 0.0, 9.80665))
            if result:
                results.append(result)
        self.assertEqual([item["activity"] for item in results], ["walking"] * 3 + ["still"] * 5)
        self.assertFalse(any(item["triggered"] for item in results[:-1]))
        self.assertTrue(results[-1]["triggered"])

    def test_sample_gap_resets_walk_history(self):
        detector = WalkingStillDetector(SequenceModel(["walking"] * 4))
        for index in range(128 + 20 * 2):
            detector.add(index * 20, (0.0, 0.0, 9.80665))
        self.assertTrue(detector.walking_seen)
        detector.add((128 + 20 * 2) * 20 + 101, (0.0, 0.0, 9.80665))
        self.assertFalse(detector.walking_seen)
        self.assertEqual(len(detector.samples), 1)


class MobileSessionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data = Path(directory.name)
        self.result_id = uuid4()
        result = self.data / str(self.result_id)
        result.mkdir()
        agent.save_json(result / "draft_plan.json", {"plan": None, "open_ids": [], "questions": [{
            "id": 1, "question": "Which direction?", "reason": "Changes the plan",
            "attempts": 0, "defaulted": False,
        }]})
        agent.save_json(result / "user_answers.json", {"answers": []})
        agent.save_json(self.data / "latest.json", {
            "result": str(self.result_id), "phase": "waiting_user", "message": "Waiting",
        })
        self.patches = [
            patch.object(agent, "DATA_DIR", self.data),
            patch.object(agent, "job", {"phase": "idle", "message": "", "result": None}),
            patch.object(agent, "unified_service", None),
            patch.object(agent, "mobile_session", None),
            patch.dict(agent.os.environ, {"PHYSIO_TOKEN": "test-token"}),
            patch.object(agent.har_model, "ensure_loaded"),
        ]
        for item in self.patches:
            item.start()
            self.addCleanup(item.stop)

    def test_session_starts_only_for_unopened_pending_questions(self):
        started = agent.start_mobile_session(mobile_request())
        self.assertTrue(started["active"])
        self.assertEqual(started["result"], str(self.result_id))
        resumed = agent.start_mobile_session(mobile_request())
        self.assertEqual(resumed["session_id"], started["session_id"])

    def test_status_recovers_triggered_session_for_notification_launch(self):
        started = agent.start_mobile_session(mobile_request())
        agent.mobile_session["active"] = False
        agent.mobile_session["prompt_ready"] = True
        current = agent.mobile_status(mobile_request())
        self.assertEqual(current["session"]["session_id"], started["session_id"])
        self.assertTrue(current["session"]["prompt_ready"])

    def test_session_keeps_accepting_samples_after_thirty_minutes(self):
        started = agent.start_mobile_session(mobile_request())
        agent.mobile_session["started_at"] -= 48 * 60 * 60
        batch = agent.MobileImuBatch(seq=0, samples=[agent.MobileImuSample(
            timestamp=1000, ax=0, ay=0, az=9.80665,
        )])
        response = agent.receive_mobile_samples(UUID(started["session_id"]), batch, mobile_request())
        self.assertTrue(response["active"])
        self.assertIsNone(response["expires_at"])
        self.assertTrue(agent.read_mobile_session(UUID(started["session_id"]), mobile_request())["active"])

    def test_prompt_open_reuses_clarification_attempt_state(self):
        started = agent.start_mobile_session(mobile_request())
        agent.mobile_session["active"] = False
        agent.mobile_session["prompt_ready"] = True
        opened = agent.open_mobile_questions(
            UUID(started["session_id"]), mobile_request(), BackgroundTasks(),
        )
        self.assertEqual([item["id"] for item in opened["questions"]], [1])
        state = agent.clarification_state(self.data / str(self.result_id))
        self.assertEqual(state["open_ids"], [1])
        self.assertEqual(state["questions"][0]["attempts"], 1)

    def test_sample_trigger_arms_one_prompt_and_stops_collection(self):
        started = agent.start_mobile_session(mobile_request())
        agent.mobile_session["detector"] = TriggerDetector()
        batch = agent.MobileImuBatch(seq=0, samples=[agent.MobileImuSample(
            timestamp=1000, ax=0, ay=0, az=9.80665,
        )])
        response = agent.receive_mobile_samples(UUID(started["session_id"]), batch, mobile_request())
        self.assertTrue(response["prompt_ready"])
        self.assertTrue(response["stop"])
        duplicate = agent.receive_mobile_samples(UUID(started["session_id"]), batch, mobile_request())
        self.assertTrue(duplicate["stop"])

    def test_mobile_token_is_mandatory(self):
        with self.assertRaises(HTTPException) as caught:
            agent.mobile_status(mobile_request("wrong"))
        self.assertEqual(caught.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
