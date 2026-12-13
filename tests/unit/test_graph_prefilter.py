import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from ideaagent.idea_graph.prefilter import rank_pairs


def card(meeting_id, idea):
    return {"meeting_id": meeting_id, "idea": idea}


class GraphPrefilterTests(unittest.TestCase):
    def test_bigram_similarity_selects_related_pairs(self):
        cards = [
            card("a", "改进会议检索方法"),
            card("b", "改进会议检索的排序"),
            card("c", "篮球比赛规则"),
            card("d", "篮球战术布置"),
        ]
        pairs = rank_pairs(cards, limit=1)
        ids = [(first["meeting_id"], second["meeting_id"]) for first, second in pairs]
        self.assertEqual(ids, [("a", "b"), ("c", "d")])

    def test_limit_truncates_pair_count(self):
        cards = [
            card("a", "改进会议检索方法"),
            card("b", "改进会议检索的排序"),
            card("c", "篮球比赛规则"),
            card("d", "篮球战术布置"),
        ]
        self.assertEqual(len(rank_pairs(cards, limit=0)), 6)
        self.assertEqual(len(rank_pairs(cards, limit=1)), 2)
        self.assertEqual(len(rank_pairs(cards, limit=2)), 4)

    def test_deterministic_across_calls(self):
        cards = [card(f"c{index}", f"研究课题主题 {index}") for index in range(6)]
        self.assertEqual(rank_pairs(cards, limit=3), rank_pairs(cards, limit=3))

    def test_fewer_than_two_cards_returns_empty(self):
        self.assertEqual(rank_pairs([], limit=8), [])
        self.assertEqual(rank_pairs([card("a", "单卡")], limit=8), [])

    def test_tuples_ordered_by_meeting_id(self):
        cards = [card("z", "主题 Z"), card("a", "主题 A"), card("m", "主题 M")]
        pairs = rank_pairs(cards, limit=0)
        self.assertEqual(len(pairs), 3)
        for first, second in pairs:
            self.assertLess(first["meeting_id"], second["meeting_id"])

    def test_summary_fallback_when_idea_missing(self):
        cards = [
            {"meeting_id": "x", "summary": "会议检索"},
            {"meeting_id": "y", "summary": "会议检索排序"},
            {"meeting_id": "w", "summary": "篮球规则"},
        ]
        pairs = rank_pairs(cards, limit=1)
        ids = {(first["meeting_id"], second["meeting_id"]) for first, second in pairs}
        self.assertIn(("x", "y"), ids)


if __name__ == "__main__":
    unittest.main()
