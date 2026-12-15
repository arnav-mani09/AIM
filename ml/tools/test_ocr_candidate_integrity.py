"""Reject malformed OCR evidence before track votes or training labels."""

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


class OCRCandidateIntegrityTest(unittest.TestCase):
    def readers(self):
        return (jersey_numbers.best_reading, jersey_model.best_reading)

    def test_invalid_probabilities_are_not_labels_or_below_cutoff_observations(self):
        for reader in self.readers():
            for confidence in (-0.1, 1.1, float("inf"), float("nan"), True, "0.95", None):
                with self.subTest(reader=reader.__module__, confidence=confidence):
                    with self.assertRaisesRegex(ValueError, "OCR candidate"):
                        reader([["12", confidence]])

    def test_invalid_label_shapes_and_characters_are_rejected(self):
        for reader in self.readers():
            for number in (12, "", "X", "123", "-1", "１"):
                with self.subTest(reader=reader.__module__, number=number):
                    with self.assertRaisesRegex(ValueError, "OCR candidate"):
                        reader([[number, 0.95]])

    def test_malformed_collections_have_explicit_errors(self):
        for reader in self.readers():
            for candidates in (None, {}, [["12"]], [["12", 0.95, "extra"]], [None]):
                with self.subTest(reader=reader.__module__, candidates=candidates):
                    with self.assertRaisesRegex(ValueError, "OCR candidate"):
                        reader(candidates)

    def test_existing_valid_numbers_cutoffs_and_leading_zero_abstention_remain(self):
        for reader in self.readers():
            for number in ("0", "00", "7", "12", "99"):
                with self.subTest(reader=reader.__module__, number=number):
                    self.assertEqual(reader([[number, 0.3]]), number)
                    self.assertIsNone(reader([[number, 0.299]]))
            self.assertIsNone(reader([["01", 0.95]]))
            self.assertEqual(reader([["12", 0.95], ["12", 0.95]]), "12")
            self.assertIsNone(reader([["12", 0.45], ["23", 0.45]]))

    def test_invalid_ocr_probability_cannot_become_number_evidence(self):
        with self.assertRaisesRegex(ValueError, "OCR candidate"):
            jersey_numbers.vote([["7", 0.4, [["12", 2.0]]], ["7", 0.8, [["12", 2.0]]]])

    def test_bound_but_invalid_ocr_probability_cannot_become_training_data(self):
        with tempfile.TemporaryDirectory(prefix="aim-invalid-ocr-") as directory:
            root = Path(directory)
            stem = jersey_model.GAMES["mitty"]
            (root / f"{stem}.crops.pkl").write_bytes(pickle.dumps([
                ("7", 0.4, b"synthetic-a"), ("7", 0.8, b"synthetic-b"),
            ]))
            (root / f"{stem}.reads.json").write_text(json.dumps([
                ["7", 0.4, [["12", 2.0]]], ["7", 0.8, [["12", 2.0]]],
            ]))
            (root / f"{stem}.jerseys.json").write_text(json.dumps({"7": {"number": "12", "confidence": 0.95}}))
            with patch.object(jersey_model, "JER", root):
                with self.assertRaisesRegex(ValueError, "OCR candidate"):
                    jersey_model.training_set("mitty")


if __name__ == "__main__":
    unittest.main()
