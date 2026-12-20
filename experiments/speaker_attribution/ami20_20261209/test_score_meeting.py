"""Checks for meeting-level matching, missing data, and person deduplication."""

import unittest

import numpy as np

from score_meeting import match_cluster, recovered_people, reference_gallery, transcript_clusters


def vector(index, scale=1):
    value = np.zeros(256)
    value[index] = scale
    return value.tolist()


class MeetingScoreTests(unittest.TestCase):
    def test_reference_vectors_are_normalized_before_averaging_and_invalid_skipped(self):
        records = [{"oracle_speaker_metadata": {"A": {"global_id": "person"}},
                    "speaker_embeddings": {"A": embedding}}
                   for embedding in (vector(0), vector(1, 3), None)]
        gallery, counts = reference_gallery(records, ["person"])
        self.assertEqual(counts["person"], 2)
        np.testing.assert_allclose(gallery["person"][:2], [2 ** -0.5, 2 ** -0.5])

    def test_truth_does_not_follow_cosine_prediction(self):
        truth = {"A": [[0, 10]], "B": [[10, 20]]}
        gallery = {"A": np.array(vector(0)), "B": np.array(vector(1))}
        row, _, _ = match_cluster("speaker", [[0, 10]], vector(1), truth, gallery)
        self.assertEqual(row["true_person"], "A")
        self.assertEqual(row["predicted_person"], "B")
        self.assertFalse(row["identity_correct"])

    def test_mixed_argmax_is_retained_but_does_not_count_as_clear_match(self):
        truth = {"A": [[0, 6]], "B": [[6, 10]]}
        gallery = {"A": np.array(vector(0)), "B": np.array(vector(1))}
        row, _, _ = match_cluster("speaker", [[0, 10]], vector(0), truth, gallery)
        self.assertTrue(row["identity_correct"])
        self.assertTrue(row["mixed"])
        self.assertFalse(row["clearly_matched"])

    def test_no_forced_unique_identity_and_people_are_deduplicated(self):
        truth = {"A": [[0, 10]], "B": [[10, 20]]}
        gallery = {"A": np.array(vector(0)), "B": np.array(vector(1))}
        rows = [match_cluster(label, [[0, 10]], vector(0), truth, gallery)[0] for label in ("x", "y")]
        self.assertEqual([row["predicted_person"] for row in rows], ["A", "A"])
        self.assertEqual(recovered_people(rows), {"A"})

    def test_missing_voice_is_unscorable_instead_of_a_wrong_prediction(self):
        row, _, _ = match_cluster("speaker", [[0, 10]], None,
                                  {"A": [[0, 10]]}, {"A": np.array(vector(0))})
        self.assertIsNone(row["identity_correct"])
        self.assertFalse(row["identity_scorable"])
        self.assertFalse(row["clearly_matched"])

    def test_saved_unassigned_words_are_not_given_the_segment_label(self):
        transcript = {"segments": [{"speaker": "x", "words": [
            {"speaker": "x", "start": 0, "end": 2},
            {"speaker": "x", "start": 1, "end": 3},
            {"start": 3, "end": 4},
        ]}]}
        intervals, counts = transcript_clusters(transcript, 10)
        self.assertEqual(intervals, {"x": [[0, 3]]})
        self.assertEqual(counts, {"x": 2})


if __name__ == "__main__":
    unittest.main()
