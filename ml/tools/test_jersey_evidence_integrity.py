"""Synthetic jersey artifacts only: no OCR, model loading, or network."""

import copy
import json
from pathlib import Path
import pickle
import tempfile
import unittest
from unittest.mock import patch

try:
    from . import jersey_model, jersey_numbers
except ImportError:
    import jersey_model
    import jersey_numbers


class JerseyEvidenceIntegrityTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="aim-jersey-binding-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.stem = jersey_model.GAMES["mitty"]
        self.crops = [("7", 0.4, b"crop-a"), ("7", 0.8, b"crop-b")]
        self.reads = [["7", 0.4, [["12", 0.95]]], ["7", 0.8, [["12", 0.95]]]]
        self.votes = {"7": {"number": "12", "confidence": 0.95}}
        self.preds = [[["12", 0.95]], [["12", 0.95]]]
        for module, name in ((jersey_model, "JER"), (jersey_numbers, "OUT")):
            changed = patch.object(module, name, self.root)
            changed.start()
            self.addCleanup(changed.stop)
        self.write()

    def write(self):
        self.path = self.root / f"{self.stem}.crops.pkl"
        self.path.write_bytes(pickle.dumps(self.crops))
        (self.root / f"{self.stem}.reads.json").write_text(json.dumps(self.reads))
        (self.root / f"{self.stem}.jerseys.json").write_text(json.dumps(self.votes))
        (self.root / f"{self.stem}.preds-synthetic.json").write_text(json.dumps(self.preds))

    def test_valid_training_labels_and_model_votes_are_preserved(self):
        self.assertEqual(jersey_model.training_set("mitty"), [(b"crop-a", "12"), (b"crop-b", "12")])
        vote = jersey_model.vote_model(self.stem, "synthetic")["7"]
        self.assertEqual((vote["number"], vote["agree"], vote["crops"]), ("12", 2, 2))

    def test_integer_crop_ids_bind_to_json_string_track_keys(self):
        self.crops = [(7, time, jpeg) for _, time, jpeg in self.crops]
        self.write()
        self.assertEqual(jersey_model.training_set("mitty"), [(b"crop-a", "12"), (b"crop-b", "12")])

    def test_invalid_ocr_shape_and_clock_are_rejected_with_clear_errors(self):
        variants = [None, [], ["7", 0.4], ["7", True, []], ["7", float("nan"), []],
                    ["7", float("inf"), []], ["7", -0.4, []]]
        for first_read in variants:
            with self.subTest(first_read=first_read):
                (self.root / f"{self.stem}.reads.json").write_text(json.dumps([first_read, self.reads[1]]))
                with self.assertRaisesRegex(ValueError, "OCR"):
                    jersey_model.training_set("mitty")

    def test_valid_ocr_output_keeps_crop_order_and_identity(self):
        with patch.object(jersey_numbers, "read_batch", return_value=[[["12", 0.95]], []]):
            path = jersey_numbers.read_crops(self.path, local=True)
        self.assertEqual(json.loads(path.read_text()), [["7", 0.4, [["12", 0.95]]], ["7", 0.8, []]])

    def test_training_rejects_missing_or_extra_ocr_rows(self):
        for reads in (self.reads[:1], self.reads + [self.reads[0]]):
            with self.subTest(count=len(reads)):
                (self.root / f"{self.stem}.reads.json").write_text(json.dumps(reads))
                with self.assertRaisesRegex(ValueError, "OCR"):
                    jersey_model.training_set("mitty")

    def test_training_rejects_wrong_track_time_and_reordered_ocr(self):
        original = copy.deepcopy(self.reads)
        for track, time in (("8", 0.4), ("7", 0.5)):
            reads = copy.deepcopy(original)
            reads[0][:2] = [track, time]
            with self.subTest(track=track, time=time):
                (self.root / f"{self.stem}.reads.json").write_text(json.dumps(reads))
                with self.assertRaisesRegex(ValueError, "OCR"):
                    jersey_model.training_set("mitty")
        (self.root / f"{self.stem}.reads.json").write_text(json.dumps(list(reversed(original))))
        with self.assertRaisesRegex(ValueError, "OCR"):
            jersey_model.training_set("mitty")

    def test_training_rejects_vote_not_supported_by_bound_reads(self):
        self.votes["7"]["number"] = "23"
        self.write()
        with self.assertRaisesRegex(ValueError, "vote"):
            jersey_model.training_set("mitty")

    def test_training_rejects_invalid_vote_confidence(self):
        for confidence in (-0.1, 1.1, float("nan"), float("inf"), True, None, "0.95"):
            with self.subTest(confidence=confidence):
                self.votes["7"]["confidence"] = confidence
                self.write()
                with self.assertRaisesRegex(ValueError, "Jersey vote"):
                    jersey_model.training_set("mitty")

    def test_training_rejects_nonmapping_vote_collections_and_entries(self):
        for votes in ([], {"7": []}, {"7": None}, {"7": "12"}):
            with self.subTest(votes=votes):
                self.votes = votes
                self.write()
                with self.assertRaisesRegex(ValueError, "Jersey vote"):
                    jersey_model.training_set("mitty")

    def test_model_vote_rejects_missing_or_extra_prediction_rows(self):
        for preds in (self.preds[:1], self.preds + [self.preds[0]]):
            with self.subTest(count=len(preds)):
                (self.root / f"{self.stem}.preds-synthetic.json").write_text(json.dumps(preds))
                with self.assertRaisesRegex(ValueError, "prediction"):
                    jersey_model.vote_model(self.stem, "synthetic")

    def test_failed_ocr_cardinality_does_not_overwrite_existing_read_file(self):
        read_path = self.root / f"{self.stem}.reads.json"
        previous = read_path.read_bytes()
        for returned in ([[]], [[], [], []]):
            with self.subTest(count=len(returned)), patch.object(jersey_numbers, "read_batch", return_value=returned):
                with self.assertRaisesRegex(ValueError, "OCR"):
                    jersey_numbers.read_crops(self.path, local=True)
                self.assertEqual(read_path.read_bytes(), previous)

    def votes_for(self, numbers):
        self.crops = [("7", index / 10, b"synthetic") for index in range(len(numbers))]
        self.reads = [[track, time, [[number, 0.95]]] for (track, time, _), number in zip(self.crops, numbers)]
        self.preds = [[[number, 0.95]] for number in numbers]
        self.write()
        return jersey_numbers.vote(self.reads)["7"], jersey_model.vote_model(self.stem, "synthetic")["7"]

    def test_tied_votes_cannot_publish_an_encounter_order_jersey_identity(self):
        for numbers in (["12"] * 3 + ["23"] * 3, ["23"] * 3 + ["12"] * 3):
            with self.subTest(numbers=numbers):
                for source, vote in zip(("ocr", "model"), self.votes_for(numbers)):
                    with self.subTest(source=source):
                        self.assertIsNone(vote["number"])
                        self.assertEqual(vote["confidence"], 0.0)
                        self.assertEqual(vote["votes"], {"12": 3, "23": 3})

    def test_unique_majority_and_unanimous_votes_keep_existing_rules(self):
        for numbers in (["12"] * 4 + ["23"] * 3, ["12"] * 2):
            with self.subTest(numbers=numbers):
                for vote in self.votes_for(numbers):
                    self.assertEqual(vote["number"], "12")
                    self.assertGreater(vote["confidence"], 0)

    def test_unsupported_or_insufficient_votes_stay_unknown(self):
        for numbers in (["12"], ["12", "23", "34"]):
            with self.subTest(numbers=numbers):
                for vote in self.votes_for(numbers):
                    self.assertIsNone(vote["number"])

    def test_tied_ocr_candidate_scores_cannot_choose_a_number_by_order(self):
        for readings in ([["12", 0.95], ["23", 0.95]], [["23", 0.95], ["12", 0.95]]):
            for reader in (jersey_model.best_reading, jersey_numbers.best_reading):
                with self.subTest(readings=readings, reader=reader.__module__):
                    self.assertIsNone(reader(readings))

    def test_repeated_same_number_and_unique_best_candidate_remain_readable(self):
        for readings in ([["12", 0.95], ["12", 0.95]], [["23", 0.90], ["12", 0.95]],
                         [["05", 0.99], ["12", 0.95]]):
            for reader in (jersey_model.best_reading, jersey_numbers.best_reading):
                with self.subTest(readings=readings, reader=reader.__module__):
                    self.assertEqual(reader(readings), "12")


if __name__ == "__main__":
    unittest.main()
