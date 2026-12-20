import unittest

import numpy as np

from analyze_all import metrics, rank_probes, select_threshold, unit


class ThresholdAnalysisTests(unittest.TestCase):
    def row(self, person, best, score, margin, known=True):
        return {"code": "meeting", "label": person, "person": person, "best_person": best,
                "s1": score, "margin": margin, "known": known, "mixed": False}

    def test_metrics_separate_rejection_wrong_identity_and_unknown_false_identification(self):
        rows = [self.row("A", "A", 0.9, 0.4), self.row("B", "A", 0.8, 0.3),
                self.row("C", "C", 0.4, 0.3), self.row("X", "B", 0.7, 0.2, False)]
        result = metrics(rows, 0.5, 0.1)
        self.assertEqual(result["known_correct"], 1)
        self.assertEqual(result["known_wrong"], 1)
        self.assertEqual(result["known_rejected"], 1)
        self.assertEqual(result["unknown_false_identifications"], 1)

    def test_joint_threshold_uses_margin_to_reject_high_score_impostor(self):
        rows = [self.row("A", "A", 0.9, 0.5), self.row("B", "B", 0.8, 0.4),
                self.row("X", "A", 0.95, 0.02, False)]
        selected, _, _ = select_threshold(rows)
        self.assertIsNotNone(selected)
        self.assertGreater(selected["m"], 0.02)
        result = metrics(rows, selected["t"], selected["m"])
        self.assertEqual(result["known_correct"], 2)
        self.assertEqual(result["unknown_false_identifications"], 0)

    def test_all_rejected_does_not_count_as_successful_threshold(self):
        rows = [self.row("A", "B", 0.9, 0.5), self.row("X", "B", 0.8, 0.4, False)]
        selected, _, _ = select_threshold(rows)
        self.assertIsNone(selected)

    def test_gallery_is_fixed_and_probe_does_not_become_a_reference(self):
        gallery = {"A": {"vector": np.array([1.0, 0])}, "B": {"vector": np.array([0, 1.0])}}
        probe = {"code": "test", "part": "probe", "label": "cluster", "person": "X",
                 "purity": 1, "mixed": False, "valid_vector": True, "vector": np.array([0.8, 0.6])}
        ranked, pairs = rank_probes([probe], gallery, {"A", "B"})
        self.assertEqual(set(gallery), {"A", "B"})
        self.assertEqual(ranked[0]["best_person"], "A")
        self.assertAlmostEqual(ranked[0]["margin"], 0.2)
        self.assertEqual(len(pairs), 2)
        self.assertIsNone(unit([0, 0]))

    def test_runtime_conflicts_reject_all_clusters_competing_for_one_person(self):
        rows = [self.row("A", "A", 0.9, 0.4), self.row("X", "A", 0.8, 0.3, False)]
        result = metrics(rows, 0.5, 0.1, resolve_conflicts=True)
        self.assertEqual(result["conflict_rejected_clusters"], 2)
        self.assertEqual(result["known_correct"], 0)
        self.assertEqual(result["unknown_false_identifications"], 0)


if __name__ == "__main__":
    unittest.main()
