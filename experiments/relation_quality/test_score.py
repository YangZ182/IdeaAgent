"""Hand-computed examples verifying score.py's precision/recall logic.

Run either:
    python -m unittest experiments.relation_quality.test_score -v
    python experiments/relation_quality/test_score.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import compute_metrics, compute_production_stats  # noqa: E402


class TestComputeMetrics(unittest.TestCase):
    def test_precision_recall_hand_computed(self):
        # 7 hand-built pairs (first->second direction only).
        labels = {
            ("a", "b"): "refinement",       # tp refinement
            ("c", "d"): "refinement",       # fn refinement (model none)
            ("e", "f"): "none",             # fp refinement (model refinement, gt none)
            ("g", "h"): "objection",        # fn objection + fp method_transfer
            ("i", "j"): "method_transfer",  # tp method_transfer
            ("k", "l"): "dependency",       # tp dependency
            ("m", "n"): "none",             # correct none
        }
        decisions = {
            ("a", "b"): [{"source_id": "a", "target_id": "b", "relation": "refinement"}],
            ("c", "d"): [],
            ("e", "f"): [{"source_id": "e", "target_id": "f", "relation": "refinement"}],
            ("g", "h"): [{"source_id": "g", "target_id": "h", "relation": "method_transfer"}],
            ("i", "j"): [{"source_id": "i", "target_id": "j", "relation": "method_transfer"}],
            ("k", "l"): [{"source_id": "k", "target_id": "l", "relation": "dependency"}],
            ("m", "n"): [],
        }
        m = compute_metrics(labels, decisions)

        r = m["per_relation"]["refinement"]
        self.assertEqual((r["tp"], r["fp"], r["fn"]), (1, 1, 1))
        self.assertAlmostEqual(r["precision"], 0.5)
        self.assertAlmostEqual(r["recall"], 0.5)

        o = m["per_relation"]["objection"]
        self.assertEqual((o["tp"], o["fp"], o["fn"]), (0, 0, 1))
        self.assertIsNone(o["precision"])
        self.assertEqual(o["recall"], 0.0)

        mt = m["per_relation"]["method_transfer"]
        self.assertEqual((mt["tp"], mt["fp"], mt["fn"]), (1, 1, 0))
        self.assertAlmostEqual(mt["precision"], 0.5)
        self.assertEqual(mt["recall"], 1.0)

        d = m["per_relation"]["dependency"]
        self.assertEqual((d["tp"], d["fp"], d["fn"]), (1, 0, 0))
        self.assertEqual(d["precision"], 1.0)
        self.assertEqual(d["recall"], 1.0)

        self.assertEqual(m["miss"], 1)  # only c,d (refinement -> none)

    def test_miss_counts_gt_edge_model_none(self):
        labels = {("a", "b"): "refinement"}
        decisions = {("a", "b"): []}
        m = compute_metrics(labels, decisions)
        self.assertEqual(m["miss"], 1)

    def test_reverse_direction_not_counted_as_first_to_second(self):
        # A reverse edge must not count as a first->second prediction.
        labels = {("a", "b"): "refinement"}
        decisions = {
            ("a", "b"): [{"source_id": "b", "target_id": "a", "relation": "refinement"}]
        }
        m = compute_metrics(labels, decisions)
        self.assertEqual(m["per_relation"]["refinement"]["tp"], 0)
        self.assertEqual(m["per_relation"]["refinement"]["fn"], 1)


class TestProductionStats(unittest.TestCase):
    def test_production_stats(self):
        decisions = {
            ("a", "b"): [{"relation": "refinement"}],
            ("c", "d"): [],
            ("e", "f"): [{"relation": "objection"}, {"relation": "objection"}],
        }
        s = compute_production_stats(decisions)
        self.assertEqual(s["n_pairs"], 3)
        self.assertEqual(s["n_pairs_with_edge"], 2)
        self.assertEqual(s["total_edges"], 3)
        self.assertAlmostEqual(s["edge_production_rate"], 2 / 3)
        self.assertAlmostEqual(s["empty_judgment_rate"], 1 / 3)
        self.assertEqual(s["relation_counts"], {"refinement": 1, "objection": 2})


if __name__ == "__main__":
    unittest.main(verbosity=2)
