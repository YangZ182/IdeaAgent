"""Local people, meeting links and source-bound meeting memories."""

import json
import math
import shutil
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4


def now():
    return datetime.now(timezone.utc).isoformat()


class MemoryStore:
    def __init__(self, connect, meetings_dir, legacy_dir, pipeline):
        self.connect = connect
        self.meetings_dir = meetings_dir
        self.legacy_dir = legacy_dir
        self.pipeline = pipeline

    @staticmethod
    def migrate(db):
        db.executescript("""
            CREATE TABLE IF NOT EXISTS people (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, is_self INTEGER NOT NULL DEFAULT 0,
                merged_into TEXT REFERENCES people(id), created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS voice_samples (
                person_id TEXT NOT NULL REFERENCES people(id), meeting_id TEXT NOT NULL,
                label TEXT NOT NULL, model TEXT NOT NULL, vector TEXT NOT NULL, origin TEXT NOT NULL,
                PRIMARY KEY(meeting_id, label)
            );
            CREATE TABLE IF NOT EXISTS meeting_speakers (
                meeting_id TEXT NOT NULL REFERENCES meetings(id), label TEXT NOT NULL,
                person_id TEXT REFERENCES people(id), method TEXT NOT NULL, score REAL,
                PRIMARY KEY(meeting_id, label)
            );
            CREATE TABLE IF NOT EXISTS meeting_memories (
                meeting_id TEXT PRIMARY KEY REFERENCES meetings(id), summary TEXT NOT NULL,
                items TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS context_uses (
                meeting_id TEXT NOT NULL REFERENCES meetings(id), source_id TEXT NOT NULL REFERENCES meetings(id),
                source_version INTEGER NOT NULL, selected INTEGER NOT NULL,
                PRIMARY KEY(meeting_id, source_id)
            );
            CREATE TABLE IF NOT EXISTS memory_actions (
                id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, action TEXT NOT NULL, details TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS legacy_imports (
                source_id TEXT PRIMARY KEY, meeting_id TEXT NOT NULL REFERENCES meetings(id)
            );
        """)
        columns = {row[1] for row in db.execute("PRAGMA table_info(meetings)")}
        for column, definition in (("stale", "INTEGER NOT NULL DEFAULT 0"),
                                   ("revision", "INTEGER NOT NULL DEFAULT 0"),
                                   ("excluded_history", "TEXT NOT NULL DEFAULT '[]'")):
            if column not in columns:
                db.execute(f"ALTER TABLE meetings ADD COLUMN {column} {definition}")
        if "person_id" not in {row[1] for row in db.execute("PRAGMA table_info(grants)")}:
            db.execute("ALTER TABLE grants ADD COLUMN person_id TEXT REFERENCES people(id)")

    def people(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("""
                SELECT p.*, COUNT(DISTINCT s.meeting_id) AS meeting_count FROM people p
                LEFT JOIN meeting_speakers s ON s.person_id=p.id
                WHERE p.merged_into IS NULL GROUP BY p.id ORDER BY p.is_self DESC, p.created_at DESC
            """)]

    def speakers(self, meeting_id):
        with self.connect() as db:
            return [dict(row) for row in db.execute("""
                SELECT s.*, p.name, p.is_self FROM meeting_speakers s
                LEFT JOIN people p ON p.id=s.person_id WHERE s.meeting_id=? ORDER BY s.label
            """, (meeting_id,))]

    @staticmethod
    def invalidate(db, ids):
        for meeting_id in set(ids):
            db.execute("UPDATE meetings SET stale=1 WHERE id=?", (meeting_id,))
            db.execute("UPDATE meetings SET stale=1 WHERE id IN "
                       "(SELECT meeting_id FROM context_uses WHERE source_id=?)", (meeting_id,))

    def change_person(self, person_id, name=None, is_self=None, merge_into=None):
        with self.connect() as db:
            person = db.execute("SELECT * FROM people WHERE id=? AND merged_into IS NULL", (person_id,)).fetchone()
            if person is None:
                raise ValueError("人物不存在。")
            affected = [row[0] for row in db.execute("SELECT meeting_id FROM meeting_speakers WHERE person_id=?", (person_id,))]
            if merge_into:
                target = db.execute("SELECT * FROM people WHERE id=? AND merged_into IS NULL", (merge_into,)).fetchone()
                if target is None or merge_into == person_id:
                    raise ValueError("请选择其他有效人物。")
                affected += [row[0] for row in db.execute("SELECT meeting_id FROM meeting_speakers WHERE person_id=?", (merge_into,))]
                db.execute("UPDATE meeting_speakers SET person_id=?, method='manual' WHERE person_id=?", (merge_into, person_id))
                db.execute("UPDATE voice_samples SET person_id=? WHERE person_id=?", (merge_into, person_id))
                db.execute("UPDATE grants SET person_id=? WHERE person_id=?", (merge_into, person_id))
                if person["is_self"]:
                    db.execute("UPDATE people SET is_self=1 WHERE id=?", (merge_into,))
                db.execute("UPDATE people SET merged_into=?,is_self=0 WHERE id=?", (merge_into, person_id))
            else:
                if name is not None:
                    name = " ".join(name.split())
                    if not name:
                        raise ValueError("姓名不能为空。")
                    db.execute("UPDATE people SET name=? WHERE id=?", (name[:100], person_id))
                if is_self is not None:
                    if is_self:
                        affected += [row[0] for row in db.execute(
                            "SELECT s.meeting_id FROM meeting_speakers s JOIN people p ON p.id=s.person_id WHERE p.is_self=1")]
                        db.execute("UPDATE people SET is_self=0")
                    db.execute("UPDATE people SET is_self=? WHERE id=?", (int(is_self), person_id))
            if merge_into or is_self is not None:
                self.invalidate(db, affected)
            db.execute("INSERT INTO memory_actions(created_at,action,details) VALUES (?,?,?)",
                       (now(), "person_change", json.dumps({"before": dict(person), "name": name,
                        "is_self": is_self, "merge_into": merge_into}, ensure_ascii=False)))

    def assign(self, meeting_id, label, person_id, add_sample=False):
        audio = self.pipeline.read_json(self.meetings_dir / meeting_id / "audio.json", {})
        vector = self.pipeline.unit_vector((audio.get("speaker_embeddings") or {}).get(label))
        with self.connect() as db:
            old = db.execute("SELECT * FROM meeting_speakers WHERE meeting_id=? AND label=?", (meeting_id, label)).fetchone()
            if old is None:
                raise ValueError("本场说话人不存在。")
            if person_id and db.execute("SELECT id FROM people WHERE id=? AND merged_into IS NULL", (person_id,)).fetchone() is None:
                raise ValueError("人物不存在。")
            if add_sample and (not person_id or vector is None):
                raise ValueError("该说话人没有可登记的声纹。")
            db.execute("UPDATE meeting_speakers SET person_id=?,method='manual',score=NULL WHERE meeting_id=? AND label=?",
                       (person_id, meeting_id, label))
            # A corrected enrollment must never keep training the former identity.
            db.execute("DELETE FROM voice_samples WHERE meeting_id=? AND label=? AND person_id IS NOT ?",
                       (meeting_id, label, person_id))
            if add_sample:
                db.execute("INSERT OR REPLACE INTO voice_samples VALUES (?,?,?,?,?,?)",
                           (person_id, meeting_id, label, self.pipeline.SPEAKER_MODEL, json.dumps(vector), "manual"))
            self.invalidate(db, [meeting_id])
            db.execute("INSERT INTO memory_actions(created_at,action,details) VALUES (?,?,?)",
                       (now(), "speaker_change", json.dumps({"before": dict(old), "person_id": person_id})))

    def identify(self, meeting_id, chunks):
        audio = self.pipeline.read_json(self.meetings_dir / meeting_id / "audio.json", {})
        embeddings = audio.get("speaker_embeddings") or {}
        calibration = self.pipeline.read_json(self.legacy_dir / "speaker_calibration.json", {})
        minimum, margin = calibration.get("min_similarity"), calibration.get("min_margin")
        calibrated = (calibration.get("model") == self.pipeline.SPEAKER_MODEL and calibration.get("validated") is True
                      and type(minimum) in (int, float) and 0 < minimum <= 1
                      and type(margin) in (int, float) and 0 < margin <= 2)
        with self.connect() as db:
            manual = {row["label"]: row for row in db.execute(
                "SELECT * FROM meeting_speakers WHERE meeting_id=?", (meeting_id,))}
            references = [(row["person_id"], self.pipeline.unit_vector(json.loads(row["vector"])))
                          for row in db.execute("SELECT v.* FROM voice_samples v JOIN people p ON p.id=v.person_id "
                                                "WHERE v.model=? AND p.merged_into IS NULL", (self.pipeline.SPEAKER_MODEL,))]
            proposals = []
            for label in sorted({c["speaker"] for c in chunks} | set(embeddings)):
                if label in manual:
                    continue
                vector = self.pipeline.unit_vector(embeddings.get(label))
                scores = {}
                if vector:
                    for person_id, reference in references:
                        if reference and len(reference) == len(vector):
                            score = math.fsum(a*b for a, b in zip(vector, reference))
                            scores[person_id] = max(score, scores.get(person_id, -1))
                ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
                best_id, best = ranked[0] if ranked else (None, None)
                accepted = calibrated and best is not None and best >= minimum and (
                    len(ranked) == 1 or best - ranked[1][1] >= margin)
                new_voice = vector is not None and (not ranked or (calibrated and best < minimum))
                proposals.append((label, vector, best_id if accepted else None, best, new_voice))
            counts = Counter(item[2] for item in proposals if item[2])
            occupied = {row["person_id"] for row in manual.values() if row["person_id"]}
            for label, vector, person_id, score, new_voice in proposals:
                method = "automatic" if person_id else "unknown"
                if person_id and (counts[person_id] > 1 or person_id in occupied):
                    person_id, method, new_voice = None, "conflict", False
                if new_voice:
                    person_id, method = str(uuid4()), "new"
                    db.execute("INSERT INTO people(id,name,created_at) VALUES (?,?,?)",
                               (person_id, f"未命名人物 {person_id[:6]}", now()))
                    db.execute("INSERT INTO voice_samples VALUES (?,?,?,?,?,?)",
                               (person_id, meeting_id, label, self.pipeline.SPEAKER_MODEL, json.dumps(vector), "initial"))
                db.execute("INSERT INTO meeting_speakers VALUES (?,?,?,?,?)", (meeting_id, label, person_id, method, score))
        return self.speakers(meeting_id)

    def candidates(self, meeting_id):
        people = self.speakers(meeting_id)
        others = {p["person_id"] for p in people if p["person_id"] and not p["is_self"]}
        solo_self = bool(people) and all(p["person_id"] and p["is_self"] for p in people)
        wanted = others or ({p["person_id"] for p in people} if solo_self else set())
        with self.connect() as db:
            current = db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
            excluded = set(json.loads(current["excluded_history"]))
            found = {}
            for person_id in sorted(wanted):
                rows = db.execute("""SELECT DISTINCT m.id,m.title,m.created_at,n.summary,n.items,n.version
                    FROM meetings m JOIN meeting_speakers s ON s.meeting_id=m.id
                    JOIN meeting_memories n ON n.meeting_id=m.id WHERE s.person_id=? AND m.id<>?
                    AND m.created_at < ? AND m.status IN ('draft','published') AND m.stale=0
                    ORDER BY m.created_at DESC LIMIT 20""", (person_id, meeting_id, current["created_at"])).fetchall()
                for row in rows:
                    if row["id"] not in excluded:
                        found[row["id"]] = dict(row)
            # Round-robin through each person's most recent ten, then order the union by time.
            per_person = []
            for person_id in sorted(wanted):
                linked = {r[0] for r in db.execute("SELECT meeting_id FROM meeting_speakers WHERE person_id=?", (person_id,))}
                per_person.append(sorted((r for r in found.values() if r["id"] in linked),
                                         key=lambda r: (r["created_at"], r["id"]), reverse=True)[:10])
            selected = {}
            for index in range(10):
                for rows in per_person:
                    if index < len(rows) and len(selected) < 20:
                        selected[rows[index]["id"]] = rows[index]
        result = []
        for row in sorted(selected.values(), key=lambda r: (r["created_at"], r["id"]), reverse=True):
            items = json.loads(row.pop("items"))
            row["summary"] = (row["summary"] + "\n" + "\n".join(item["text"] for item in items))[:600]
            result.append(row)
        return result

    def save_memory(self, meeting_id, plan, chunks):
        indexed = {c["chunk_index"]: c for c in chunks}
        items = []
        for item in plan.memory_items:
            if all(index in indexed for index in item["evidence_ids"]):
                items.append({**item, "quotes": [{"chunk_index": index,
                    "start": indexed[index]["start_timestamp"], "text": indexed[index]["content"]}
                    for index in item["evidence_ids"]]})
        summary = plan.meeting_note or "；".join(c["content"] for c in chunks)[:300]
        with self.connect() as db:
            old = db.execute("SELECT * FROM meeting_memories WHERE meeting_id=?", (meeting_id,)).fetchone()
            if old and (old["summary"] != summary or json.loads(old["items"]) != items):
                self.invalidate(db, [meeting_id])
            version = old["version"] + 1 if old else 1
            db.execute("INSERT OR REPLACE INTO meeting_memories VALUES (?,?,?,?)",
                       (meeting_id, summary, json.dumps(items, ensure_ascii=False), version))

    def save_context(self, meeting_id, candidates, selected):
        with self.connect() as db:
            db.execute("DELETE FROM context_uses WHERE meeting_id=?", (meeting_id,))
            db.executemany("INSERT INTO context_uses VALUES (?,?,?,?)", [
                (meeting_id, item["id"], item["version"], int(item["id"] in selected)) for item in candidates])

    def context(self, meeting_id):
        with self.connect() as db:
            rows = db.execute("""SELECT c.*,m.title,m.created_at FROM context_uses c
                JOIN meetings m ON m.id=c.source_id WHERE c.meeting_id=? ORDER BY m.created_at DESC""", (meeting_id,)).fetchall()
        snapshot = self.pipeline.read_json(self.meetings_dir / meeting_id / "history_context.json", {})
        summaries = {item["id"]: item["summary"] for item in snapshot.get("candidates", [])}
        return [{**dict(row), "summary": summaries.get(row["source_id"], "")} for row in rows]

    def import_preview(self):
        library = self.pipeline.read_json(self.legacy_dir / "speaker_library.json", {"contacts": {}, "samples": []})
        records, missing = [], []
        for folder in sorted(self.legacy_dir.iterdir()) if self.legacy_dir.exists() else []:
            if not folder.is_dir():
                continue
            try:
                UUID(folder.name)
            except ValueError:
                continue
            if (folder / "report.md").is_file():
                records.append(folder.name)
                if not (folder / "audio.json").is_file():
                    missing.append({"id": folder.name, "message": "缺少原始转写/声纹，仍可导入报告。"})
        with self.connect() as db:
            imported = {row[0] for row in db.execute("SELECT source_id FROM legacy_imports")}
        return {"people": len(library["contacts"]), "meetings": len(records),
                "pending": [item for item in records if item not in imported], "warnings": missing}

    def import_legacy(self):
        preview = self.import_preview()
        library = self.pipeline.read_json(self.legacy_dir / "speaker_library.json", {"contacts": {}, "samples": []})
        completed, failures = [], []
        with self.connect() as db:
            for person_id, name in library["contacts"].items():
                db.execute("INSERT OR IGNORE INTO people(id,name,created_at) VALUES (?,?,?)", (person_id, name, now()))
        for source_id in preview["pending"]:
            folder = self.legacy_dir / source_id
            with self.connect() as db:
                collision = db.execute("SELECT id FROM meetings WHERE id=?", (source_id,)).fetchone()
            meeting_id = str(uuid4()) if collision else source_id
            target = self.meetings_dir / meeting_id
            try:
                target.mkdir(exist_ok=True)
                for name in ("audio.m4a", "audio.json", "input.json", "report.md", "research.json", "draft_plan.json", "user_answers.json"):
                    if (folder / name).is_file():
                        shutil.copy2(folder / name, target / name)
                chunks = self.pipeline.read_json(target / "input.json", [])
                if not chunks and (target / "audio.json").is_file():
                    chunks = self.pipeline.load_transcript(target / "audio.json")
                    self.pipeline.save_json(target / "input.json", chunks)
                created_at = datetime.fromtimestamp((folder / "report.md").stat().st_mtime, timezone.utc).isoformat()
                with self.connect() as db:
                    db.execute("INSERT INTO meetings(id,title,original_name,status,message,created_at) VALUES (?,?,?,?,?,?)",
                               (meeting_id, f"导入会议 {source_id[:8]}", "legacy", "draft", "已导入，请审核。", created_at))
                    db.execute("INSERT INTO legacy_imports VALUES (?,?)", (source_id, meeting_id))
                    for sample in library["samples"]:
                        if sample["result_id"] == source_id and sample["contact_id"] in library["contacts"]:
                            db.execute("INSERT OR REPLACE INTO meeting_speakers VALUES (?,?,?,'manual',NULL)",
                                       (meeting_id, sample["label"], sample["contact_id"]))
                            vector = self.pipeline.unit_vector(sample.get("vector"))
                            if vector:
                                db.execute("INSERT OR REPLACE INTO voice_samples VALUES (?,?,?,?,?,?)",
                                           (sample["contact_id"], meeting_id, sample["label"], sample["model"], json.dumps(vector), "imported"))
                    # Legacy memory remains an original transcript excerpt.
                    if chunks:
                        summary = "；".join(c["content"] for c in chunks)[:300]
                        db.execute("INSERT INTO meeting_memories VALUES (?,?,?,1)", (meeting_id, summary, "[]"))
                completed.append(meeting_id)
            except (OSError, ValueError, KeyError, sqlite3.Error) as error:
                failures.append({"id": source_id, "message": str(error)})
        # Import enrollments whose source recordings are unavailable as reference-only samples.
        with self.connect() as db:
            for sample in library["samples"]:
                if sample["contact_id"] not in library["contacts"]:
                    continue
                vector = self.pipeline.unit_vector(sample.get("vector"))
                if vector:
                    db.execute("INSERT OR IGNORE INTO voice_samples VALUES (?,?,?,?,?,?)",
                               (sample["contact_id"], "legacy:" + sample["result_id"], sample["label"],
                                sample["model"], json.dumps(vector), "imported"))
        return {"imported": completed, "failures": failures, "warnings": preview["warnings"]}
