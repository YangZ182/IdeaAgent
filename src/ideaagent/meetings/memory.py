"""Source-bound people, voice samples and cross-meeting memory."""

import json
import math
from collections import Counter
from uuid import uuid4

from .store import MeetingStore, iso_now


class MemoryStore:
    def __init__(self, store: MeetingStore, pipeline):
        self.store = store
        self.pipeline = pipeline
        with store.connect() as db:
            self.migrate(db)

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
                PRIMARY KEY(meeting_id,label)
            );
            CREATE TABLE IF NOT EXISTS meeting_speakers (
                meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE, label TEXT NOT NULL,
                person_id TEXT REFERENCES people(id), method TEXT NOT NULL, score REAL,
                PRIMARY KEY(meeting_id,label)
            );
            CREATE TABLE IF NOT EXISTS meeting_memories (
                meeting_id TEXT PRIMARY KEY REFERENCES meetings(id) ON DELETE CASCADE,
                summary TEXT NOT NULL, items TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS context_uses (
                meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
                source_id TEXT NOT NULL REFERENCES meetings(id), source_version INTEGER NOT NULL,
                selected INTEGER NOT NULL, PRIMARY KEY(meeting_id,source_id)
            );
            CREATE TABLE IF NOT EXISTS memory_actions (
                id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, action TEXT NOT NULL, details TEXT NOT NULL
            );
        """)

    def people(self):
        with self.store.connect() as db:
            rows = db.execute("""SELECT p.*,COUNT(DISTINCT s.meeting_id) AS meeting_count FROM people p
                LEFT JOIN meeting_speakers s ON s.person_id=p.id WHERE p.merged_into IS NULL
                GROUP BY p.id ORDER BY p.is_self DESC,p.created_at DESC""").fetchall()
        return [dict(row) for row in rows]

    def create_person(self, name: str, *, is_self: bool = False) -> dict:
        clean = " ".join(name.split())
        if not clean:
            raise ValueError("姓名不能为空。")
        person_id = str(uuid4())
        with self.store.connect() as db:
            if is_self:
                db.execute("UPDATE people SET is_self=0")
            db.execute("INSERT INTO people(id,name,is_self,created_at) VALUES (?,?,?,?)",
                       (person_id, clean[:100], int(is_self), iso_now()))
        return next(person for person in self.people() if person["id"] == person_id)

    def speakers(self, meeting_id):
        with self.store.connect() as db:
            rows = db.execute("""SELECT s.*,p.name,p.is_self FROM meeting_speakers s
                LEFT JOIN people p ON p.id=s.person_id WHERE s.meeting_id=? ORDER BY s.label""",
                (meeting_id,)).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def invalidate(db, meeting_ids):
        for meeting_id in set(meeting_ids):
            db.execute("UPDATE meetings SET stale=1 WHERE id=?", (meeting_id,))
            db.execute("UPDATE meetings SET stale=1 WHERE id IN "
                       "(SELECT meeting_id FROM context_uses WHERE source_id=?)", (meeting_id,))

    def change_person(self, person_id, *, name=None, is_self=None, merge_into=None):
        with self.store.connect() as db:
            person = db.execute("SELECT * FROM people WHERE id=? AND merged_into IS NULL", (person_id,)).fetchone()
            if person is None:
                raise ValueError("人物不存在。")
            affected = [row[0] for row in db.execute(
                "SELECT meeting_id FROM meeting_speakers WHERE person_id=?", (person_id,))]
            if merge_into:
                target = db.execute("SELECT * FROM people WHERE id=? AND merged_into IS NULL", (merge_into,)).fetchone()
                if target is None or merge_into == person_id:
                    raise ValueError("请选择其他有效人物。")
                affected += [row[0] for row in db.execute(
                    "SELECT meeting_id FROM meeting_speakers WHERE person_id=?", (merge_into,))]
                db.execute("UPDATE meeting_speakers SET person_id=?,method='manual' WHERE person_id=?",
                           (merge_into, person_id))
                db.execute("UPDATE voice_samples SET person_id=? WHERE person_id=?", (merge_into, person_id))
                db.execute("UPDATE grants SET person_id=? WHERE person_id=?", (merge_into, person_id))
                if person["is_self"]:
                    db.execute("UPDATE people SET is_self=1 WHERE id=?", (merge_into,))
                db.execute("UPDATE people SET merged_into=?,is_self=0 WHERE id=?", (merge_into, person_id))
            else:
                if name is not None:
                    clean = " ".join(name.split())
                    if not clean:
                        raise ValueError("姓名不能为空。")
                    db.execute("UPDATE people SET name=? WHERE id=?", (clean[:100], person_id))
                if is_self is not None:
                    if is_self:
                        affected += [row[0] for row in db.execute(
                            "SELECT s.meeting_id FROM meeting_speakers s JOIN people p ON p.id=s.person_id "
                            "WHERE p.is_self=1")]
                        db.execute("UPDATE people SET is_self=0")
                    db.execute("UPDATE people SET is_self=? WHERE id=?", (int(is_self), person_id))
            if merge_into or is_self is not None:
                self.invalidate(db, affected)
            db.execute("INSERT INTO memory_actions(created_at,action,details) VALUES (?,?,?)",
                (iso_now(), "person_change", json.dumps({"before": dict(person), "name": name,
                 "is_self": is_self, "merge_into": merge_into}, ensure_ascii=False)))

    def assign(self, meeting_id, label, person_id, *, add_sample=False):
        audio = self.pipeline.read_json(self.store.meeting_folder(meeting_id) / "audio.json", {})
        vector = self.pipeline.unit_vector((audio.get("speaker_embeddings") or {}).get(label))
        with self.store.connect() as db:
            old = db.execute("SELECT * FROM meeting_speakers WHERE meeting_id=? AND label=?",
                             (meeting_id, label)).fetchone()
            if old is None:
                raise ValueError("本场说话人不存在。")
            if person_id and db.execute("SELECT id FROM people WHERE id=? AND merged_into IS NULL",
                                        (person_id,)).fetchone() is None:
                raise ValueError("人物不存在。")
            if add_sample and (not person_id or vector is None):
                raise ValueError("该说话人没有可登记的声纹。")
            db.execute("UPDATE meeting_speakers SET person_id=?,method='manual',score=NULL "
                       "WHERE meeting_id=? AND label=?", (person_id, meeting_id, label))
            db.execute("DELETE FROM voice_samples WHERE meeting_id=? AND label=? AND person_id IS NOT ?",
                       (meeting_id, label, person_id))
            if add_sample:
                db.execute("INSERT OR REPLACE INTO voice_samples VALUES (?,?,?,?,?,?)",
                    (person_id, meeting_id, label, self.pipeline.SPEAKER_MODEL,
                     json.dumps(vector), "manual"))
            self.invalidate(db, [meeting_id])
            db.execute("INSERT INTO memory_actions(created_at,action,details) VALUES (?,?,?)",
                (iso_now(), "speaker_assignment", json.dumps({"meeting_id": meeting_id,
                 "label": label, "before": dict(old), "person_id": person_id,
                 "add_sample": add_sample}, ensure_ascii=False)))
        return self.speakers(meeting_id)

    def identify(self, meeting_id, chunks, *, refresh=False):
        audio = self.pipeline.read_json(self.store.meeting_folder(meeting_id) / "audio.json", {})
        embeddings = audio.get("speaker_embeddings") or {}
        calibration = self.pipeline.read_json(self.store.data_dir.parent / "speaker_calibration.json", {})
        minimum, margin = calibration.get("min_similarity"), calibration.get("min_margin")
        calibrated = (calibration.get("model") == self.pipeline.SPEAKER_MODEL
                      and calibration.get("validated") is True
                      and type(minimum) in (int, float) and 0 < minimum <= 1
                      and type(margin) in (int, float) and 0 < margin <= 2)
        with self.store.connect() as db:
            existing = {row["label"]: row for row in db.execute(
                "SELECT * FROM meeting_speakers WHERE meeting_id=?", (meeting_id,))}
            if refresh:
                removable = [row["person_id"] for row in existing.values()
                             if row["method"] != "manual" and row["person_id"]]
                db.execute("DELETE FROM voice_samples WHERE meeting_id=? AND label IN "
                           "(SELECT label FROM meeting_speakers WHERE meeting_id=? AND method!='manual')",
                           (meeting_id, meeting_id))
                db.execute("DELETE FROM meeting_speakers WHERE meeting_id=? AND method!='manual'", (meeting_id,))
                existing = {label: row for label, row in existing.items() if row["method"] == "manual"}
                for person_id in removable:
                    db.execute("""DELETE FROM people WHERE id=? AND merged_into IS NULL
                        AND NOT EXISTS(SELECT 1 FROM meeting_speakers WHERE person_id=?)
                        AND NOT EXISTS(SELECT 1 FROM voice_samples WHERE person_id=?)
                        AND NOT EXISTS(SELECT 1 FROM grants WHERE person_id=?)""",
                        (person_id, person_id, person_id, person_id))
                self.invalidate(db, [meeting_id])
            references = [(row["person_id"], self.pipeline.unit_vector(json.loads(row["vector"])))
                          for row in db.execute("SELECT v.* FROM voice_samples v JOIN people p "
                          "ON p.id=v.person_id WHERE v.model=? AND p.merged_into IS NULL "
                          "AND v.meeting_id<>?", (self.pipeline.SPEAKER_MODEL, meeting_id))]
            proposals = []
            for label in sorted({chunk["speaker"] for chunk in chunks} | set(embeddings)):
                if label in existing:
                    continue
                vector = self.pipeline.unit_vector(embeddings.get(label))
                scores = {}
                if vector:
                    for person_id, reference in references:
                        if reference and len(reference) == len(vector):
                            score = math.fsum(a * b for a, b in zip(vector, reference))
                            scores[person_id] = max(score, scores.get(person_id, -1))
                ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
                best_id, best = ranked[0] if ranked else (None, None)
                accepted = calibrated and best is not None and best >= minimum and (
                    len(ranked) == 1 or best - ranked[1][1] >= margin)
                new_voice = vector is not None and (not ranked or (calibrated and best < minimum))
                proposals.append((label, vector, best_id if accepted else None, best, new_voice))
            counts = Counter(item[2] for item in proposals if item[2])
            occupied = {row["person_id"] for row in existing.values() if row["person_id"]}
            for label, vector, person_id, score, new_voice in proposals:
                method = "automatic" if person_id else "unknown"
                if person_id and (counts[person_id] > 1 or person_id in occupied):
                    person_id, method, new_voice = None, "conflict", False
                if new_voice:
                    person_id, method = str(uuid4()), "new"
                    db.execute("INSERT INTO people(id,name,created_at) VALUES (?,?,?)",
                               (person_id, f"未命名人物 {person_id[:6]}", iso_now()))
                    db.execute("INSERT INTO voice_samples VALUES (?,?,?,?,?,?)",
                        (person_id, meeting_id, label, self.pipeline.SPEAKER_MODEL,
                         json.dumps(vector), "initial"))
                db.execute("INSERT INTO meeting_speakers VALUES (?,?,?,?,?)",
                           (meeting_id, label, person_id, method, score))
        return self.speakers(meeting_id)

    def candidates(self, meeting_id):
        speakers = self.speakers(meeting_id)
        others = {row["person_id"] for row in speakers if row["person_id"] and not row["is_self"]}
        solo_self = bool(speakers) and all(row["person_id"] and row["is_self"] for row in speakers)
        wanted = others or ({row["person_id"] for row in speakers} if solo_self else set())
        if not wanted:
            return []
        with self.store.connect() as db:
            current = db.execute("SELECT * FROM meetings WHERE id=?", (meeting_id,)).fetchone()
            excluded = set(json.loads(current["excluded_history"]))
            found = {}
            per_person = []
            for person_id in sorted(wanted):
                rows = db.execute("""SELECT DISTINCT m.id,m.title,m.created_at,n.summary,n.items,n.version
                    FROM meetings m JOIN meeting_speakers s ON s.meeting_id=m.id
                    JOIN meeting_memories n ON n.meeting_id=m.id WHERE s.person_id=? AND m.id<>?
                    AND m.created_at<? AND m.status IN ('draft','published') AND m.stale=0
                    ORDER BY m.created_at DESC LIMIT 10""",
                    (person_id, meeting_id, current["created_at"])).fetchall()
                selected = []
                for row in rows:
                    if row["id"] not in excluded:
                        value = dict(row)
                        found[row["id"]] = value
                        selected.append(value)
                per_person.append(selected)
            chosen = {}
            for index in range(10):
                for rows in per_person:
                    if index < len(rows) and len(chosen) < 20:
                        chosen[rows[index]["id"]] = rows[index]
        result = []
        for row in sorted(chosen.values(), key=lambda value: (value["created_at"], value["id"]), reverse=True):
            items = json.loads(row.pop("items"))
            row["summary"] = (row["summary"] + "\n" + "\n".join(item["text"] for item in items))[:600]
            result.append(row)
        return result

    def graph_candidates(self, meeting_id, cards):
        current = self.store.meeting(meeting_id)
        excluded = set(json.loads(current["excluded_history"]))
        with self.store.connect() as db:
            rows = db.execute("""SELECT m.id,m.title,m.created_at,m.revision,n.version
                FROM meetings m LEFT JOIN meeting_memories n ON n.meeting_id=m.id
                WHERE m.id<>? AND m.created_at<? AND m.status IN ('draft','published')
                AND m.stale=0 ORDER BY m.created_at,m.id""",
                (meeting_id, current["created_at"])).fetchall()
        result = []
        for row in rows:
            if row["id"] in excluded:
                continue
            for card in cards.load_all(row["id"], revision=row["revision"],
                                       legacy_folder=self.store.meeting_folder(row["id"])):
                if card["status"] != "ready" or card["idea_id"] in excluded:
                    continue
                result.append({**dict(row), **card, "id": card["idea_id"], "summary": card["idea"],
                               "title": row["title"] if card["idea_id"] == row["id"] else card.get("title") or row["title"],
                               "version": row["version"] or row["revision"]})
        return result

    def save_memory(self, meeting_id, plan, chunks):
        indexed = {chunk["chunk_index"]: chunk for chunk in chunks}
        items = []
        for item in plan.memory_items:
            if all(index in indexed for index in item["evidence_ids"]):
                items.append({**item, "quotes": [{"chunk_index": index,
                    "start": indexed[index]["start_timestamp"], "text": indexed[index]["content"]}
                    for index in item["evidence_ids"]]})
        summary = plan.meeting_note or "；".join(chunk["content"] for chunk in chunks)[:300]
        with self.store.connect() as db:
            old = db.execute("SELECT * FROM meeting_memories WHERE meeting_id=?", (meeting_id,)).fetchone()
            if old and (old["summary"] != summary or json.loads(old["items"]) != items):
                self.invalidate(db, [meeting_id])
            version = old["version"] + 1 if old else 1
            db.execute("INSERT OR REPLACE INTO meeting_memories VALUES (?,?,?,?)",
                       (meeting_id, summary, json.dumps(items, ensure_ascii=False), version))

    def save_context(self, meeting_id, candidates, selected):
        # The foreign key tracks invalidation per source meeting. The snapshot tracks card selection.
        sources = {}
        for item in candidates:
            source = item.get("meeting_id", item["id"])
            if source not in sources or item["id"] in selected:
                sources[source] = (meeting_id, source, item["version"], int(item["id"] in selected))
        with self.store.connect() as db:
            db.execute("DELETE FROM context_uses WHERE meeting_id=?", (meeting_id,))
            db.executemany("INSERT INTO context_uses VALUES (?,?,?,?)", sources.values())

    def context(self, meeting_id):
        with self.store.connect() as db:
            rows = db.execute("""SELECT c.*,m.title,m.created_at FROM context_uses c
                JOIN meetings m ON m.id=c.source_id WHERE c.meeting_id=? ORDER BY m.created_at DESC""",
                (meeting_id,)).fetchall()
        snapshot = self.pipeline.read_json(self.store.meeting_folder(meeting_id) / "history_context.json", {})
        by_meeting = {}
        for item in snapshot.get("candidates", []):
            by_meeting.setdefault(item.get("meeting_id", item["id"]), []).append(item)
        order = {value: index for index, value in enumerate(snapshot.get("selected_ids", []))}
        history = []
        for row in rows:
            source = row["source_id"]
            if source not in by_meeting:
                history.append({**dict(row), "summary": ""})
            for item in by_meeting.get(source, []):
                history.append({**dict(row), "source_id": item["id"], "source_meeting_id": source,
                                "title": item.get("title") or row["title"], "summary": item["summary"],
                                "selected": int(item["id"] in order)})
        return sorted(history, key=lambda row: (order.get(row["source_id"], len(order)), row["source_id"]))
