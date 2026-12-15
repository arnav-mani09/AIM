"""Synthetic candidate-score contracts; no model inference or real crops."""

import json
from pathlib import Path
import pickle
import tempfile
import unittest
from unittest.mock import patch

try:
    from . import jersey_model
except ImportError:
    import jersey_model


class JerseyCandidateIntegrityTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="aim-jersey-candidates-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.patch = patch.object(jersey_model, "JER", self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.doc = {"tracks": {"7": {"group": 0}}}
        self.roster = {0: {"12", "23"}}
        (self.root / "synthetic.crops.pkl").write_bytes(pickle.dumps([
            ("7", 0.4, b"synthetic-a"), ("7", 0.8, b"synthetic-b"),
        ]))

    def vote(self, candidates, roster=None):
        (self.root / "synthetic.preds-test.json").write_text(json.dumps([candidates, candidates]))
        return jersey_model.vote_model("synthetic", "test", roster, self.doc)["7"]

    def test_tied_allowed_candidates_abstain_in_both_orders(self):
        for candidates in ([["12", 0.45], ["23", 0.45]], [["23", 0.45], ["12", 0.45]]):
            with self.subTest(candidates=candidates):
                result = self.vote(candidates, self.roster)
                self.assertIsNone(result["number"])
                self.assertEqual(result["reads"], 0)

    def test_unique_highest_probability_is_independent_of_candidate_order(self):
        for candidates in ([["12", 0.46], ["23", 0.44]], [["23", 0.44], ["12", 0.46]]):
            with self.subTest(candidates=candidates):
                self.assertEqual(self.vote(candidates, self.roster)["number"], "12")

    def test_roster_filter_runs_before_unique_winner_selection(self):
        result = self.vote([["99", 0.5], ["12", 0.45]], self.roster)
        self.assertEqual(result["number"], "12")

    def test_invalid_confidences_fail_before_voting(self):
        for probability in (-0.1, 1.1, float("nan"), float("inf"), True, "0.95", None):
            with self.subTest(probability=probability):
                with self.assertRaisesRegex(ValueError, "candidate"):
                    self.vote([["12", probability]])

    def test_invalid_candidate_shapes_and_labels_fail_before_voting(self):
        for candidates in (None, {}, [["12"]], [["12", 0.95, "extra"]],
                           [[12, 0.95]], [["", 0.95]], [["123", 0.95]],
                           [["01", 0.95]], [["-1", 0.95]], [["１２", 0.95]]):
            with self.subTest(candidates=candidates):
                with self.assertRaisesRegex(ValueError, "candidate"):
                    self.vote(candidates)

    def test_duplicate_number_candidates_are_not_independent_evidence(self):
        with self.assertRaisesRegex(ValueError, "candidate"):
            self.vote([["12", 0.95], ["12", 0.04]])

    def test_valid_legacy_single_pair_and_zero_labels_keep_existing_behavior(self):
        for number in ("0", "00", "7", "12", "99"):
            with self.subTest(number=number):
                result = self.vote([number, 0.95])
                self.assertEqual(result["number"], number)
                self.assertEqual(result["agree"], 2)

    def test_empty_and_below_cutoff_candidates_remain_unassigned(self):
        for candidates in ([], [["12", 0.84]]):
            with self.subTest(candidates=candidates):
                self.assertIsNone(self.vote(candidates)["number"])


if __name__ == "__main__":
    unittest.main()
