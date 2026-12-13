import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from ideaagent.idea_cards import CardStore, generate_idea


class IdeaCardTests(unittest.TestCase):
    def test_generation_distinguishes_empty_failure_and_ready(self):
        self.assertEqual(generate_idea("report", Mock(return_value={"idea": None}))["status"], "empty")
        self.assertEqual(generate_idea("report", Mock(return_value={}))["status"], "failed")
        self.assertEqual(generate_idea("report", Mock(return_value={"idea": "  a\n b "}))["idea"], "a b")
        client = Mock()
        self.assertEqual(generate_idea("report", client, False)["status"], "empty")
        client.assert_not_called()

    def test_versioned_storage_and_legacy_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = CardStore(root)
            meeting_id = str(uuid4())
            legacy = root / "meetings" / meeting_id
            legacy.mkdir(parents=True)
            (legacy / "report.json").write_text(json.dumps({"idea": "old"}), encoding="utf-8")
            self.assertEqual(store.idea(meeting_id, 1, legacy), "old")
            self.assertFalse(store.cards_dir.exists())
            card = store.save(meeting_id, 2, {"status": "ready", "idea": "new"})
            self.assertEqual(store.idea(meeting_id, 2, legacy), "new")
            self.assertIsNone(store.idea(meeting_id, 1, legacy))
            self.assertEqual(CardStore(root).load(meeting_id, 2), card)
            store.save(meeting_id, 3, {"status": "failed", "idea": None, "error": "failure"})
            self.assertIsNone(store.idea(meeting_id, 3, legacy))
            self.assertEqual(store.load(meeting_id, 3)["status"], "failed")
            store.delete(meeting_id)
            self.assertIsNone(store.load(meeting_id))

    def test_rejects_inconsistent_empty_cards_and_invalid_revisions(self):
        with tempfile.TemporaryDirectory() as directory:
            store = CardStore(directory)
            meeting_id = str(uuid4())
            for revision in (True, -1, 1.2, "1"):
                with self.subTest(revision=revision), self.assertRaises(ValueError):
                    store.save(meeting_id, revision, {"status": "empty", "idea": None})
            for change in ({"idea": "invalid"}, {"content_hash": "invalid"},
                           {"source_report_revision": "1"}, {"source_report_revision": True}):
                card = store.save(meeting_id, 1, {"status": "empty", "idea": None})
                card.update(change)
                store._path(meeting_id).write_text(json.dumps(card), encoding="utf-8")
                self.assertIsNone(store.load(meeting_id))

    def test_content_hash_detects_corruption_and_ids_cannot_escape_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            store = CardStore(directory)
            meeting_id = str(uuid4())
            card = store.save(meeting_id, 1, {"status": "ready", "idea": "valid"})
            card["idea"] = "tampered"
            store._path(meeting_id).write_text(json.dumps(card), encoding="utf-8")
            self.assertIsNone(store.load(meeting_id))
            with self.assertRaises(ValueError):
                store.delete("../outside")


if __name__ == "__main__":
    unittest.main()
