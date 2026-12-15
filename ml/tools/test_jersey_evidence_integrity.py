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


if __name__ == "__main__":
    unittest.main()
