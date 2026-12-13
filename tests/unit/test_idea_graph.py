import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from ideaagent.idea_graph import GraphStore, detect_mentions, judge_pair, retrieve
from ideaagent.meetings.store import MeetingStore


class IdeaGraphTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.meetings = MeetingStore(Path(self.directory.name))
        self.graph = GraphStore(self.meetings)
        self.ids = [str(uuid4()) for _ in range(10)]
        self.cards = [{"meeting_id": value, "idea": str(index), "content_hash": str(index)}
                      for index, value in enumerate(self.ids[:3])]
        with self.meetings.connect() as db:
            for index, value in enumerate(self.ids):
                db.execute("INSERT INTO meetings(id,title,original_name,status,message,created_at,updated_at) VALUES (?,?,?,'draft','',?,?)",
                           (value, value, "", f"2026-01-{index+1:02d}", ""))
        self.edge = {"source_id": self.ids[0], "target_id": self.ids[1], "relation": "objection", "base_weight": 0.6, "reason": "constraint"}

    @patch("ideaagent.idea_graph.store.RETRIEVAL_BONUS", True)
    def test_cache_feedback_restart_versions_and_time(self):
        complete = Mock(return_value={"edges": [self.edge]})
        self.graph.ensure_relations(self.cards[:2], complete)
        self.graph.ensure_relations(self.cards[:2], complete)
        self.assertEqual(complete.call_count, 1)
        self.graph.replace_feedback(self.ids[3], self.cards, self.ids[:2], [])
        self.assertAlmostEqual(self.graph.edges(self.cards, "2026-01-05")[0]["weight"], .62)
        mentions = [{"source_id": self.ids[0], "target_id": self.ids[1], "evidence": []}]
        self.graph.replace_feedback(self.ids[4], self.cards, self.ids[:2], mentions)
        self.graph.replace_feedback(self.ids[4], self.cards, self.ids[:2], mentions)
        reopened = GraphStore(self.meetings)
        edges = reopened.edges(self.cards, "2026-02-01")
        self.assertEqual(len(edges), 1)
        self.assertAlmostEqual(edges[0]["weight"], .72)
        self.assertAlmostEqual(reopened.edges(self.cards, "2026-01-04")[0]["weight"], .60)
        changed = [{**card, "content_hash": "changed"} for card in self.cards]
        self.assertEqual(reopened.edges(changed, "2026-02-01"), [])

    @patch("ideaagent.idea_graph.store.RETRIEVAL_BONUS", True)
    def test_empty_decisions_and_retrieval_cap_delete(self):
        complete = Mock(return_value={"edges": []})
        self.graph.ensure_relations(self.cards[:2], complete)
        self.graph.ensure_relations(self.cards[:2], complete)
        self.assertEqual(complete.call_count, 1)
        with self.meetings.connect() as db:
            db.execute("DELETE FROM idea_graph_pair_decisions")
        self.graph.ensure_relations(self.cards[:2], Mock(return_value={"edges": [self.edge]}))
        for value in self.ids[2:]:
            self.graph.replace_feedback(value, self.cards, self.ids[:2], [])
        self.assertAlmostEqual(self.graph.edges(self.cards, "2026-02-01")[0]["weight"], .7)
        self.graph.delete_meeting(self.ids[0])
        self.assertEqual(self.graph.edges(self.cards, "2026-02-01"), [])

    def test_ppr_two_hops_direction_and_query_weights(self):
        first, second, third = self.ids[:3]
        edges = [{**self.edge, "weight": .6},
                 {**self.edge, "source_id": second, "target_id": third, "weight": .5}]
        result = retrieve(self.cards, edges, [first], intent="objection")
        self.assertEqual(result["selected_ids"][0], first)
        self.assertIn(third, result["selected_ids"])
        self.assertEqual(result["paths"][third], [first, second, third])
        self.assertEqual(result["edges"][0]["query_weight"], 1.2)
        reverse = retrieve(self.cards, edges, [third])
        self.assertEqual(reverse["selected_ids"], [third])
        filtered = retrieve(self.cards[:1] + self.cards[2:], edges, [first])
        self.assertEqual(filtered["selected_ids"], [first])

    def test_competing_relations_change_order_and_fallbacks(self):
        first, second, third = self.ids[:3]
        edges = [{**self.edge, "weight": .6},
                 {**self.edge, "target_id": third, "relation": "method_transfer", "weight": .6}]
        objection = retrieve(self.cards, edges, [first], "objection")
        method = retrieve(self.cards, edges, [first], "method_transfer")
        self.assertEqual(objection["selected_ids"][1], second)
        self.assertEqual(method["selected_ids"][1], third)
        self.assertEqual(retrieve(self.cards, edges, [])["selected_ids"], [])
        self.assertEqual(retrieve(self.cards, [], [third, first])["selected_ids"], [third, first])
        for output in ({"edges": ["bad"]}, {"edges": [{**self.edge, "base_weight": float("nan")}]},
                       {"edges": [{**self.edge, "target_id": first}]}):
            with self.subTest(output=output), self.assertRaises(ValueError):
                judge_pair(self.cards[0], self.cards[1], Mock(return_value=output))

    def test_mentions_require_both_real_quotes(self):
        first, second = self.ids[:2]
        mention = {"source_id": first, "target_id": second,
                   "evidence": [{"card_id": first, "chunk_index": 0, "quote": "alpha"},
                                {"card_id": second, "chunk_index": 1, "quote": "beta"}]}
        chunks = [{"chunk_index": 0, "content": "alpha"}, {"chunk_index": 1, "content": "beta"}]
        self.assertEqual(len(detect_mentions(self.cards, chunks, Mock(return_value={"mentions": [mention]}))), 1)
        mention["evidence"][1]["quote"] = "invented"
        self.assertEqual(detect_mentions(self.cards, chunks, Mock(return_value={"mentions": [mention]})), [])

    def test_evidence_edges_are_atomic_and_removed_by_rerun(self):
        self.graph.ensure_relations(self.cards[:2], Mock(return_value={"edges": []}))
        mention = [{"source_id": self.ids[0], "target_id": self.ids[1], "evidence": []}]
        self.graph.replace_feedback(self.ids[4], self.cards, [], mention,
                                    complete=Mock(return_value={"edges": [self.edge]}))
        self.assertEqual(self.graph.edges(self.cards, "2026-01-05"), [])
        self.assertAlmostEqual(self.graph.edges(self.cards, "2026-02-01")[0]["weight"], .7)
        with self.assertRaises(RuntimeError):
            self.graph.replace_feedback(self.ids[4], self.cards, [], mention,
                                        complete=Mock(side_effect=RuntimeError("failure")))
        self.assertAlmostEqual(self.graph.edges(self.cards, "2026-02-01")[0]["weight"], .7)
        self.graph.replace_feedback(self.ids[4], self.cards, [], [])
        self.assertEqual(self.graph.edges(self.cards, "2026-02-01"), [])

    def test_mentions_accept_distant_discussions(self):
        first, second = self.ids[:2]
        chunks = [{"chunk_index": i, "content": f"quote {i}"} for i in range(8)]
        mention = {"source_id": first, "target_id": second, "evidence": [
            {"card_id": first, "chunk_index": 0, "quote": "quote 0"},
            {"card_id": second, "chunk_index": 7, "quote": "quote 7"}]}
        self.assertEqual(len(detect_mentions(self.cards, chunks, Mock(return_value={"mentions": [mention]}))), 1)


    def test_meeting_wide_group_expands_with_evidence_and_deduplicates_feedback(self):
        chunks = [{"chunk_index": i, "content": f"idea quote {i}"} for i in range(30)]
        group = {"card_ids": self.ids[:3], "reason": "Compare three constraints in the same decision",
                 "evidence": [{"card_id": self.ids[i], "chunk_index": index, "quote": f"idea quote {index}"}
                              for i, index in enumerate([0, 15, 29])]}
        mentions = detect_mentions(self.cards, chunks, Mock(return_value={"mentions": [group, group]}))
        self.assertEqual(len(mentions), 6)
        self.graph.ensure_relations(self.cards[:2], Mock(return_value={"edges": [self.edge]}))
        self.graph.replace_feedback(self.ids[4], self.cards, self.ids[:3], mentions)
        self.graph.replace_feedback(self.ids[4], self.cards, self.ids[:3], mentions)
        self.assertAlmostEqual(self.graph.edges(self.cards, "2026-02-01")[0]["weight"], .7)
        with self.meetings.connect() as db:
            rows = db.execute("SELECT signal,evidence_json FROM idea_graph_feedback").fetchall()
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row["signal"] == "co_mention" for row in rows))
        import json
        self.assertEqual(set(json.loads(rows[0]["evidence_json"])["card_ids"]), set(self.ids[:3]))
        group["evidence"].pop()
        self.assertEqual(detect_mentions(self.cards, chunks, Mock(return_value={"mentions": [group]})), [])

    def test_dependency_relation_accepted(self):
        edge = {**self.edge, "relation": "dependency"}
        result = judge_pair(self.cards[0], self.cards[1], Mock(return_value={"edges": [edge]}))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["relation"], "dependency")

    def test_unknown_relation_rejected(self):
        edge = {**self.edge, "relation": "unrelated"}
        with self.assertRaises(ValueError):
            judge_pair(self.cards[0], self.cards[1], Mock(return_value={"edges": [edge]}))

    def test_weight_capped_at_one(self):
        strong = {**self.edge, "base_weight": 0.95}
        self.graph.ensure_relations(self.cards[:2], Mock(return_value={"edges": [strong]}))
        mention = [{"source_id": self.ids[0], "target_id": self.ids[1], "evidence": []}]
        self.graph.replace_feedback(self.ids[3], self.cards, [], mention)
        self.graph.replace_feedback(self.ids[4], self.cards, [], mention)
        self.assertEqual(self.graph.edges(self.cards, "2026-02-01")[0]["weight"], 1.0)

    def test_retrieval_bonus_disabled_by_default(self):
        self.graph.ensure_relations(self.cards[:2], Mock(return_value={"edges": [self.edge]}))
        self.graph.replace_feedback(self.ids[3], self.cards, self.ids[:2], [])
        self.assertAlmostEqual(self.graph.edges(self.cards, "2026-02-01")[0]["weight"], 0.6)
        mention = [{"source_id": self.ids[0], "target_id": self.ids[1], "evidence": []}]
        self.graph.replace_feedback(self.ids[4], self.cards, self.ids[:2], mention)
        self.assertAlmostEqual(self.graph.edges(self.cards, "2026-02-01")[0]["weight"], 0.7)

if __name__ == "__main__":
    unittest.main()
