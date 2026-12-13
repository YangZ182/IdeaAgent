import hashlib
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from ideaagent.meetings.store import MeetingStore
from ideaagent.meetings.migration import apply_plan, build_plan, manifest


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.root_source = root / "legacy-root"
        self.subapp = root / "subapp-private"
        self.target = root / "target-runtime"
        self.root_source.mkdir()
        (self.subapp / "meetings").mkdir(parents=True)
        self.sub_meeting = str(uuid4())
        folder = self.subapp / "meetings" / self.sub_meeting
        (folder / "published").mkdir(parents=True)
        (folder / "report.md").write_text("# Published", encoding="utf-8")
        (folder / "published" / "report.md").write_text("# Published", encoding="utf-8")
        (folder / "published" / "report.json").write_text(json.dumps({"markdown": "# Published"}), encoding="utf-8")
        with closing(sqlite3.connect(self.subapp / "insighttoast.sqlite3")) as db:
            db.executescript("""
                CREATE TABLE meetings(id TEXT PRIMARY KEY,title TEXT,original_name TEXT,status TEXT,
                    message TEXT,created_at TEXT,published_at TEXT,stale INTEGER DEFAULT 0,
                    revision INTEGER DEFAULT 0,excluded_history TEXT DEFAULT '[]');
                CREATE TABLE grants(id TEXT PRIMARY KEY,meeting_id TEXT,participant_name TEXT,
                    code_hash TEXT,created_at TEXT,expires_at TEXT,revoked_at TEXT,person_id TEXT);
                CREATE TABLE people(id TEXT PRIMARY KEY,name TEXT,is_self INTEGER,merged_into TEXT,created_at TEXT);
                CREATE TABLE meeting_speakers(meeting_id TEXT,label TEXT,person_id TEXT,method TEXT,score REAL);
                CREATE TABLE meeting_memories(meeting_id TEXT,summary TEXT,items TEXT,version INTEGER);
                CREATE TABLE context_uses(meeting_id TEXT,source_id TEXT,source_version INTEGER,selected INTEGER);
            """)
            db.execute("INSERT INTO meetings VALUES (?,?,?,?,?,?,?,?,?,?)", (self.sub_meeting,
                "Published meeting", "sample.m4a", "published", "done", "2026-01-01T00:00:00+00:00",
                "2026-01-02T00:00:00+00:00", 0, 1, "[]"))
            self.code_hash = hashlib.sha256(b"existing-access-code").hexdigest()
            self.person_id = str(uuid4())
            db.execute("INSERT INTO people VALUES (?,?,?,?,?)",
                       (self.person_id, "Known person", 0, None, "2026-01-01T00:00:00+00:00"))
            db.execute("INSERT INTO grants VALUES (?,?,?,?,?,?,?,?)", (str(uuid4()), self.sub_meeting,
                "Reader", self.code_hash, "2026-01-02T00:00:00+00:00", None, None, self.person_id))
            db.execute("INSERT INTO meeting_speakers VALUES (?,?,?,?,?)",
                       (self.sub_meeting, "SPEAKER_00", self.person_id, "manual", None))
            db.execute("INSERT INTO meeting_memories VALUES (?,?,?,?)",
                       (self.sub_meeting, "Summary", "[]", 1))
            db.execute("INSERT INTO context_uses VALUES (?,?,?,?)",
                       (self.sub_meeting, self.sub_meeting, 1, 1))
            db.commit()
        collision = self.root_source / self.sub_meeting
        collision.mkdir()
        (collision / "report.md").write_text("# Root collision", encoding="utf-8")
        self.root_report = str(uuid4())
        report_folder = self.root_source / self.root_report
        report_folder.mkdir()
        (report_folder / "report.md").write_text("# Draft", encoding="utf-8")
        (report_folder / "audio.json").write_text("{}", encoding="utf-8")
        self.root_audio = str(uuid4())
        audio_folder = self.root_source / self.root_audio
        audio_folder.mkdir()
        (audio_folder / "audio.m4a").write_bytes(b"audio")

    def tearDown(self):
        self.temp.cleanup()

    def test_migration_extracts_legacy_idea_without_model_calls(self):
        from ideaagent.idea_cards import CardStore
        source = self.root_source / self.root_report / "report.json"
        source.write_text(json.dumps({"idea": "A reusable research idea", "report_markdown": "# Draft"}), encoding="utf-8")
        plan = build_plan(self.root_source, self.subapp, self.target)
        self.assertFalse(self.target.exists())
        apply_plan(plan, self.subapp, self.target)
        cards = CardStore(self.target)
        self.assertEqual(cards.idea(self.root_report, 0), "A reusable research idea")
        original = cards._path(self.root_report).read_bytes()
        apply_plan(plan, self.subapp, self.target)
        self.assertEqual(cards._path(self.root_report).read_bytes(), original)

    def test_preview_is_read_only_and_apply_is_idempotent(self):
        source_hash, _ = manifest(self.subapp / "meetings" / self.sub_meeting)
        plan = build_plan(self.root_source, self.subapp, self.target)
        self.assertFalse(self.target.exists())
        self.assertEqual(plan["summary"], {"subapp": 1, "root": 3, "published": 1,
                                          "draft": 2, "retryable": 1})
        first = apply_plan(plan, self.subapp, self.target)
        self.assertEqual(len(first["imported"]), 4)
        self.assertEqual(first["quick_check"], "ok")
        self.assertEqual(first["foreign_key_errors"], [])
        second = apply_plan(plan, self.subapp, self.target)
        self.assertEqual(second["imported"], [])
        self.assertEqual(second["skipped"], 4)
        self.assertEqual(manifest(self.subapp / "meetings" / self.sub_meeting)[0], source_hash)

        store = MeetingStore(self.target)
        self.assertEqual(len(store.list_meetings()), 4)
        self.assertEqual(store.meeting(self.root_report)["status"], "draft")
        self.assertEqual(store.meeting(self.root_audio)["status"], "retryable")
        self.assertIsNotNone(store.published_file(self.sub_meeting, "report.md"))
        with store.connect() as db:
            self.assertEqual(db.execute("SELECT code_hash FROM grants").fetchone()[0], self.code_hash)
            mappings = {row["source_key"]: row["meeting_id"]
                        for row in db.execute("SELECT * FROM migration_sources")}
            self.assertEqual(len(mappings), 4)
            self.assertEqual(mappings[f"subapp:{self.sub_meeting}"], self.sub_meeting)
            self.assertNotEqual(mappings[f"root:{self.sub_meeting}"], self.sub_meeting)
            self.assertEqual(db.execute("SELECT meeting_id FROM grants").fetchone()[0], self.sub_meeting)
            self.assertEqual(db.execute("SELECT meeting_id FROM meeting_speakers").fetchone()[0], self.sub_meeting)
            context = db.execute("SELECT meeting_id,source_id FROM context_uses").fetchone()
            self.assertEqual(tuple(context), (self.sub_meeting, self.sub_meeting))


if __name__ == "__main__":
    unittest.main()
