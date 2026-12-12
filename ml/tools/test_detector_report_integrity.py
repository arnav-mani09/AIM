"""Synthetic report accounting controls; no real dataset or prediction artifacts."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import detector_report as report


class DetectorReportIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.label = {"image_id": 1, "category_id": 3, "bbox": [0, 0, 100, 100]}
        self.prediction = {"image_id": 1, "category_id": 3, "bbox": [0, 20, 100, 100], "score": 0.9}

    def run_score_fixture(self, true_score, false_score):
        label = {"image_id": 1, "category_id": 0, "bbox": [0, 0, 20, 20]}
        predictions = [{**label, "score": true_score},
                       {**label, "bbox": [50, 50, 20, 20], "score": false_score}]
        coco = {"images": [{"id": 1, "file_name": "synthetic.jpg", "width": 100, "height": 100}],
                "categories": [{"id": index, "name": name} for index, name in enumerate(
                    ("ball", "player", "referee", "rim"))], "annotations": [label]}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / "data/dataset"
            (data / "annotations").mkdir(parents=True)
            (data / "annotations/instances_val2017.json").write_text(json.dumps(coco))
            run = root / "runs/synthetic"
            run.mkdir(parents=True)
            (run / "val_predictions.json").write_text(json.dumps(predictions))
            with patch.multiple(report, ML=root, DATA=data), \
                    patch("sys.argv", ["detector_report.py", "synthetic"]), \
                    patch.object(report.cv2, "imread", return_value=np.zeros((100, 100, 3), dtype=np.uint8)), \
                    patch.object(report.cv2, "imwrite", return_value=True), redirect_stdout(StringIO()):
                report.main()
            result = json.loads((run / "report.json").read_text())["ball"]
        return result, label, predictions

    def test_cutoff_search_includes_exact_decimal_score_boundaries(self):
        for hundredths in range(5, 96, 5):
            score = hundredths / 100
            with self.subTest(score=score):
                result, _, _ = self.run_score_fixture(score, score - 0.01)
                self.assertEqual(result["cutoff"], score)
                self.assertEqual(result["recall"], 1.0)
                self.assertEqual(result["precision"], 1.0)

    def test_saved_cutoff_reproduces_reported_metrics(self):
        result, label, predictions = self.run_score_fixture(0.9, 0.35)
        found, missed, wrong = report.match({1: [label]}, {1: predictions}, 0, result["cutoff"])
        self.assertEqual(result["recall"], len(found) / (len(found) + len(missed)))
        self.assertEqual(result["precision"], len(found) / (len(found) + len(wrong)))

    def test_rim_subgroup_denominators_follow_matched_annotations(self):
        coco = {
            "images": [{"id": 1, "file_name": "synthetic.jpg", "width": 800, "height": 1000}],
            "categories": [{"id": index, "name": name} for index, name in enumerate(
                ("ball", "player", "referee", "rim"))],
            "annotations": [self.label, {**self.label, "bbox": [200, 100, 100, 100]},
                            {**self.label, "bbox": [400, 200, 100, 100]}],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root / "data/dataset"
            (data / "annotations").mkdir(parents=True)
            (data / "annotations/instances_val2017.json").write_text(json.dumps(coco))
            run = root / "runs/synthetic"
            run.mkdir(parents=True)
            (run / "val_predictions.json").write_text(json.dumps([self.prediction]))
            with patch.multiple(report, ML=root, DATA=data), \
                    patch("sys.argv", ["detector_report.py", "synthetic"]), \
                    patch.object(report.cv2, "imread", return_value=np.zeros((1000, 800, 3), dtype=np.uint8)), \
                    patch.object(report.cv2, "imwrite", return_value=True), redirect_stdout(StringIO()):
                report.main()
            result = json.loads((run / "report.json").read_text())
        self.assertEqual(result["rim_main"], {"recall": 0.0, "labels": 2})
        self.assertEqual(result["rim_ceiling"], {"recall": 1.0, "labels": 1})
        self.assertEqual(result["rim"]["labels"], 3)
        self.assertAlmostEqual(result["rim"]["recall"], 1 / 3)
        self.assertEqual(result["rim"]["precision"], 1.0)

    def test_default_match_still_returns_predictions_for_overlay_consumers(self):
        found, missed, wrong = report.match({1: [self.label]}, {1: [self.prediction]}, 3, 0.5)
        self.assertIs(found[0], self.prediction)
        self.assertEqual((missed, wrong), ([], []))

    def test_label_mode_uses_same_matching_and_returns_matched_target(self):
        duplicate = {**self.prediction, "score": 0.8}
        found, missed, wrong = report.match({1: [self.label]}, {1: [duplicate, self.prediction]},
                                          3, 0.5, matched_labels=True)
        self.assertIs(found[0], self.label)
        self.assertEqual(missed, [])
        self.assertEqual(wrong, [duplicate])

    def test_label_mode_preserves_unmatched_predictions_and_missed_labels(self):
        foreign = {**self.prediction, "bbox": [500, 500, 100, 100]}
        result = report.match({1: [self.label]}, {1: [foreign]}, 3, 0.5, matched_labels=True)
        self.assertEqual(result, ([], [self.label], [foreign]))

    def test_label_mode_preserves_cutoff_and_category_filtering(self):
        for category, cutoff in ((3, 0.95), (2, 0.5)):
            with self.subTest(category=category, cutoff=cutoff):
                default = report.match({1: [self.label]}, {1: [self.prediction]}, category, cutoff)
                labels = report.match({1: [self.label]}, {1: [self.prediction]},
                                      category, cutoff, matched_labels=True)
                self.assertEqual(labels, default)


if __name__ == "__main__":
    unittest.main()
