"""Persistent relation decisions and meeting-scoped reinforcement."""

import json
from itertools import combinations

from .relations import PROMPT_VERSION, card_id, judge_pair

RETRIEVAL_BONUS = False


class GraphStore:
    def __init__(self, meeting_store):
        self.meetings = meeting_store
        with self.meetings.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS idea_graph_pair_decisions (
                    first_id TEXT NOT NULL, second_id TEXT NOT NULL,
                    first_hash TEXT NOT NULL, second_hash TEXT NOT NULL,
                    prompt_version TEXT NOT NULL, edges_json TEXT NOT NULL,
                    source_meeting_id TEXT,
                    PRIMARY KEY(first_id,second_id,first_hash,second_hash,prompt_version)
                );
                CREATE TABLE IF NOT EXISTS idea_graph_feedback (
                    meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
                    first_id TEXT NOT NULL, second_id TEXT NOT NULL,
                    first_hash TEXT NOT NULL, second_hash TEXT NOT NULL,
                    signal TEXT NOT NULL, evidence_json TEXT NOT NULL,
                    PRIMARY KEY(meeting_id,first_id,second_id)
                );
                CREATE TABLE IF NOT EXISTS idea_graph_meeting_relations (
                    source_meeting_id TEXT NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
                    first_id TEXT NOT NULL, second_id TEXT NOT NULL,
                    first_hash TEXT NOT NULL, second_hash TEXT NOT NULL,
                    prompt_version TEXT NOT NULL, edges_json TEXT NOT NULL,
                    PRIMARY KEY(source_meeting_id,first_id,second_id)
                );
                CREATE TABLE IF NOT EXISTS idea_graph_pair_candidates (
                    first_id TEXT NOT NULL, second_id TEXT NOT NULL,
                    first_hash TEXT NOT NULL, second_hash TEXT NOT NULL,
                    prompt_version TEXT NOT NULL,
                    PRIMARY KEY(first_id,second_id,first_hash,second_hash,prompt_version)
                );
            ''')

    @staticmethod
    def _key(first, second):
        first, second = sorted((first, second), key=card_id)
        return (card_id(first), card_id(second), first["content_hash"], second["content_hash"], PROMPT_VERSION)

    def ensure_relations(self, cards, complete, pairs=None):
        prefiltered = bool(pairs)
        if not pairs:
            pairs = combinations(cards, 2)
        for first, second in pairs:
            key = self._key(first, second)
            with self.meetings.connect() as db:
                if prefiltered:
                    db.execute("INSERT OR IGNORE INTO idea_graph_pair_candidates VALUES (?,?,?,?,?)", key)
                cached = db.execute('''SELECT 1 FROM idea_graph_pair_decisions WHERE
                    first_id=? AND second_id=? AND first_hash=? AND second_hash=? AND prompt_version=?''', key).fetchone()
            if cached is None:
                edges = judge_pair(first, second, complete)
                with self.meetings.connect() as db:
                    db.execute("INSERT OR IGNORE INTO idea_graph_pair_decisions VALUES (?,?,?,?,?,?,NULL)",
                               (*key, json.dumps(edges, ensure_ascii=False)))

    def edges(self, cards, before):
        indexed = {card_id(card): card for card in cards}
        with self.meetings.connect() as db:
            rows = db.execute('''SELECT d.* FROM idea_graph_pair_decisions d
                LEFT JOIN meetings m ON m.id=d.source_meeting_id
                WHERE d.source_meeting_id IS NULL OR (m.created_at<? AND m.status IN ('draft','published') AND m.stale=0)''', (before,)).fetchall()
            meeting_rows = db.execute('''SELECT d.first_id,d.second_id,d.first_hash,d.second_hash,
                d.prompt_version,d.edges_json,d.source_meeting_id FROM idea_graph_meeting_relations d
                JOIN meetings m ON m.id=d.source_meeting_id
                WHERE m.created_at<? AND m.status IN ('draft','published') AND m.stale=0
                ORDER BY m.created_at''', (before,)).fetchall()
            rows = [*rows, *meeting_rows]
            feedback = db.execute('''SELECT f.* FROM idea_graph_feedback f JOIN meetings m ON m.id=f.meeting_id
                WHERE m.created_at<? AND m.status IN ('draft','published') AND m.stale=0''', (before,)).fetchall()
        increments = {}
        for event in feedback:
            key = (event["first_id"], event["second_id"], event["first_hash"], event["second_hash"])
            counts = increments.setdefault(key, {"co_mention": 0, "co_retrieval": 0})
            counts[event["signal"]] += 1
        found = {}
        for row in rows:
            first, second = indexed.get(row["first_id"]), indexed.get(row["second_id"])
            if (not first or not second or row["prompt_version"] != PROMPT_VERSION
                    or first["content_hash"] != row["first_hash"] or second["content_hash"] != row["second_hash"]):
                continue
            key = (row["first_id"], row["second_id"], row["first_hash"], row["second_hash"])
            counts = increments.get(key, {})
            bonus = 0.10 * counts.get("co_mention", 0)
            if RETRIEVAL_BONUS:
                bonus += min(0.10, 0.02 * counts.get("co_retrieval", 0))
            for edge in json.loads(row["edges_json"]):
                found[(edge["source_id"], edge["target_id"])] = {**edge, "weight": min(1.0, edge["base_weight"] + bonus)}
        return list(found.values())

    def replace_feedback(self, meeting_id, cards, selected_ids, mentions, complete=None):
        indexed = {card_id(card): card for card in cards}
        events = {}
        for first_id, second_id in combinations(dict.fromkeys(value for value in selected_ids if value in indexed), 2):
            first, second = sorted((first_id, second_id))
            events[(first, second)] = ("co_retrieval", {"selected_ids": list(selected_ids)})
        for mention in mentions:
            first, second = sorted((mention["source_id"], mention["target_id"]))
            if first in indexed and second in indexed and first != second:
                evidence = mention["evidence"]
                if "card_ids" in mention:
                    evidence = {"card_ids": mention["card_ids"], "reason": mention["reason"], "quotes": evidence}
                events[(first, second)] = ("co_mention", evidence)
        new_relations = []
        if complete is not None:
            for (first, second), (signal, evidence) in events.items():
                if signal != "co_mention":
                    continue
                key = self._key(indexed[first], indexed[second])
                with self.meetings.connect() as db:
                    existing = db.execute('''SELECT edges_json FROM idea_graph_pair_decisions WHERE
                        first_id=? AND second_id=? AND first_hash=? AND second_hash=? AND prompt_version=?''', key).fetchone()
                if existing is None or not json.loads(existing["edges_json"]):
                    edges = judge_pair(indexed[first], indexed[second], complete, evidence=evidence)
                    if edges:
                        new_relations.append((str(meeting_id), *key, json.dumps(edges, ensure_ascii=False)))
        with self.meetings.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM idea_graph_feedback WHERE meeting_id=?", (str(meeting_id),))
            db.execute("DELETE FROM idea_graph_meeting_relations WHERE source_meeting_id=?", (str(meeting_id),))
            for (first, second), (signal, evidence) in events.items():
                db.execute("INSERT INTO idea_graph_feedback VALUES (?,?,?,?,?,?,?)",
                           (str(meeting_id), first, second, indexed[first]["content_hash"], indexed[second]["content_hash"], signal,
                            json.dumps(evidence, ensure_ascii=False)))
            db.executemany("INSERT INTO idea_graph_meeting_relations VALUES (?,?,?,?,?,?,?)", new_relations)

    def delete_meeting(self, meeting_id, db=None):
        if db is None:
            with self.meetings.connect() as connection:
                self.delete_meeting(meeting_id, connection)
            return
        value = str(meeting_id)
        # Include cards from superseded revisions as well as the legacy meeting node.
        pattern = value + "-I[0-9]*"
        for table, source in (("idea_graph_feedback", "meeting_id"),
                              ("idea_graph_pair_decisions", "source_meeting_id"),
                              ("idea_graph_meeting_relations", "source_meeting_id"),
                              ("idea_graph_pair_candidates", None)):
            where = "first_id=? OR second_id=? OR first_id GLOB ? OR second_id GLOB ?"
            args = (value, value, pattern, pattern)
            if source:
                where += f" OR {source}=?"
                args += (value,)
            db.execute(f"DELETE FROM {table} WHERE {where}", args)
