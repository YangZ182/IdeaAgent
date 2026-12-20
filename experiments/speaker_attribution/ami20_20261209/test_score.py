"""Synthetic checks for the quantities used in the four evaluation figures."""

import unittest
from copy import deepcopy
from io import BytesIO
import zipfile
from xml.etree import ElementTree

from score import der_components, label_clusters, make_pairs, select_threshold, transcript_consistency, word_reference


class ScoringTests(unittest.TestCase):
    def test_der_uses_optimal_labels_and_separates_error_components(self):
        detail, mapping = der_components(
            {"A": [[0, 10]], "B": [[10, 20]]},
            {"x": [[0, 6]], "y": [[8, 20]], "z": [[22, 24]]}, 25)
        self.assertEqual(mapping, {"x": "A", "y": "B"})
        self.assertEqual(detail["reference_seconds"], 20)
        self.assertEqual(detail["miss_seconds"], 2)
        self.assertEqual(detail["false_alarm_seconds"], 2)
        self.assertEqual(detail["confusion_seconds"], 2)
        self.assertAlmostEqual(detail["der"], 0.3)

    def test_overlap_counts_two_speaker_seconds(self):
        detail, _ = der_components({"A": [[0, 2]], "B": [[0, 2]]}, {"x": [[0, 2]]}, 2)
        self.assertEqual(detail["reference_seconds"], 4)
        self.assertEqual(detail["miss_seconds"], 2)
        self.assertAlmostEqual(detail["der"], 0.5)

    def test_mixed_clusters_remain_in_verification_pairs(self):
        record = {"recording_code": "sample", "part": "enroll", "offset_seconds": 0,
                  "duration_seconds": 10, "segments": [{"start": 0, "end": 10, "speaker": "x"}],
                  "speaker_embeddings": {"x": [1, 0]}}
        enrolled = label_clusters(record, {"A": [[0, 5]], "B": [[5, 10]]}, "test")
        queried = [{**enrolled[0], "part": "probe"}]
        pairs, decisions = make_pairs(enrolled, queried)
        self.assertTrue(enrolled[0]["mixed"])
        self.assertTrue(enrolled[0]["scorable"])
        self.assertEqual(len(pairs), 1)
        self.assertTrue(pairs[0]["enroll_mixed"])
        self.assertEqual(len(decisions), 1)

    def test_threshold_selection_never_uses_test_pairs(self):
        development = [{"partition": "development", "same": True, "score": 0.8},
                       {"partition": "development", "same": False, "score": 0.5}]
        threshold, _ = select_threshold(development)
        polluted = development + [{"partition": "test", "same": True, "score": 0.1},
                                  {"partition": "test", "same": False, "score": 0.99}]
        self.assertEqual(threshold, 0.8)
        self.assertEqual(select_threshold(polluted)[0], threshold)

    def test_reference_keeps_only_words_and_does_not_bridge_silence(self):
        archive = BytesIO()
        with zipfile.ZipFile(archive, "w") as output:
            output.writestr("words/demo.A.words.xml", """<root>
                <w starttime="-1" endtime="1">one</w>
                <w starttime="1" endtime="2">two</w>
                <vocalsound starttime="2" endtime="3"/>
                <w starttime="3" endtime="5">three</w>
                <w starttime="6" endtime="6">zero</w>
                </root>""")
        meeting = ElementTree.fromstring('<meeting observation="demo"><speaker nxt_agent="A" global_name="person"/></meeting>')
        with zipfile.ZipFile(archive) as source:
            truth, _ = word_reference(source, meeting, 4)
        self.assertEqual(truth, {"person": [[0, 2], [3, 4]]})

    def test_transcript_agreement_maps_labels_and_counts_unassigned_words(self):
        transcript = {"segments": [{"words": [
            {"start": 0, "end": 1, "speaker": "old_a"},
            {"start": 1, "end": 2, "speaker": "old_b"},
            {"start": 3, "end": 4, "speaker": "old_a"},
        ]}]}
        original = deepcopy(transcript)
        record = {"recording_code": "demo", "offset_seconds": 0, "duration_seconds": 5,
                  "segments": [{"start": 0, "end": 1, "speaker": "new_y"},
                               {"start": 1, "end": 2, "speaker": "new_x"}]}
        result = transcript_consistency(transcript, record)
        self.assertEqual(result["agreeing_words_after_mapping"], 2)
        self.assertEqual(result["new_unassigned_words"], 1)
        self.assertAlmostEqual(result["word_label_agreement"], 2 / 3)
        self.assertEqual(transcript, original)


if __name__ == "__main__":
    unittest.main()
