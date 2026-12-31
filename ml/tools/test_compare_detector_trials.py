"""Synthetic paired-evaluation evidence checks; no model, images or cloud calls."""

import copy
import json
from pathlib import Path
import tempfile
import unittest

from compare_detector_trials import compare_trials
from local_detector_baseline import CATEGORIES, digest, evaluate, file_record


class TrialComparisonTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.annotations = self.root / "annotations.json"
        self.source = self.root / "source.py"
        self.source.write_text("synthetic source")
        self.image = self.root / "frame.jpg"
        self.image.write_bytes(b"synthetic image")
        self.coco = {
            "categories": [{"id": category, "name": name} for category, name in CATEGORIES.items()],
            "images": [{"id": 1, "width": 100, "height": 80, "file_name": "frame.jpg"}],
            "annotations": [{"id": 1, "image_id": 1, "category_id": 0, "bbox": [10, 10, 5, 5]}]}
        self.write(self.annotations, self.coco)
        self.baseline = self.make_evaluation("baseline", b"old checkpoint")
        self.candidate = self.make_evaluation("candidate", b"new checkpoint")
        self.training = self.root / "training"
        self.training.mkdir()
        (self.training / "aim_yolox_m.pth").write_bytes(b"new checkpoint")
        self.summary = {
            "best_ap": 0.5, "initialization": {
                "mode": "basketball_warm_start", "sha256": digest(self.baseline / "weights.pth")},
            "training_inputs": {"consumed_files_sha256": {
                "annotations/instances_val2017.json": digest(self.annotations)}}}
        self.write(self.training / "summary.json", self.summary)

    def write(self, path, value):
        path.write_text(json.dumps(value))

    def make_evaluation(self, name, weights):
        folder = self.root / name
        folder.mkdir()
        checkpoint = folder / "weights.pth"
        checkpoint.write_bytes(weights)
        self.write(folder / "annotations.json", self.coco)
        predictions = [{"image_id": 1, "category_id": 0, "bbox": [10, 10, 5, 5], "score": 0.9}]
        self.write(folder / "predictions.json", predictions)
        manifest = {
            "checkpoint": file_record(checkpoint), "annotations": file_record(self.annotations),
            "images": [file_record(self.image)], "protocol": {"device": "cpu", "cutoff": 0.2},
            "dependencies": {"synthetic": "1"}, "runtime": {"synthetic": True},
            "categories": self.coco["categories"],
            "files": [file_record(path) for path in (
                self.source, self.image, self.annotations, checkpoint, folder / "annotations.json")]}
        self.write(folder / "manifest.json", manifest)
        result, _ = evaluate(self.coco, predictions, [1])
        result.update(status="complete", failure=None, provenance_verified_after=True,
                      manifest_sha256=digest(folder / "manifest.json"))
        self.write(folder / "result.json", result)
        return folder

    def compare(self):
        return compare_trials(self.baseline, self.candidate, self.training)

    def test_valid_pair_preserves_unknown_denominators_and_never_promotes(self):
        report = self.compare()
        self.assertFalse(report["production_promoted"])
        self.assertEqual(report["classes"]["ball"]["matched_delta"], 0)
        self.assertIsNone(report["classes"]["player"]["candidate"]["annotation_agreement_recall"])
        self.assertEqual(report["validation_images"], 1)
        self.assertEqual(len(report["evidence"]), 8)

    def test_partial_failed_or_unverified_results_reject(self):
        original = json.loads((self.candidate / "result.json").read_text())
        for changes in ({"status": "partial"}, {"failure": {"type": "TimeoutError"}},
                        {"provenance_verified_after": False}, {"manifest_sha256": "0" * 64}):
            with self.subTest(changes=changes):
                self.write(self.candidate / "result.json", {**original, **changes})
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    self.compare()

    def test_stale_source_rejects(self):
        self.source.write_text("changed source")
        with self.assertRaisesRegex(ValueError, "Provenance changed"):
            self.compare()

    def test_changed_predictions_cannot_keep_saved_metrics(self):
        self.write(self.candidate / "predictions.json", [])
        with self.assertRaisesRegex(ValueError, "recomputed"):
            self.compare()

    def test_changed_saved_metrics_reject(self):
        result = json.loads((self.candidate / "result.json").read_text())
        result["metrics"]["ball"]["matched"] = 2
        self.write(self.candidate / "result.json", result)
        with self.assertRaisesRegex(ValueError, "recomputed"):
            self.compare()

    def test_mismatched_pair_metadata_rejects(self):
        original = json.loads((self.candidate / "manifest.json").read_text())
        for field in ("protocol", "dependencies", "runtime", "categories", "images"):
            with self.subTest(field=field):
                manifest = copy.deepcopy(original)
                manifest[field] = {"different": True}
                self.write(self.candidate / "manifest.json", manifest)
                result = json.loads((self.candidate / "result.json").read_text())
                result["manifest_sha256"] = digest(self.candidate / "manifest.json")
                self.write(self.candidate / "result.json", result)
                with self.assertRaisesRegex(ValueError, f"differs in {field}"):
                    self.compare()

    def test_wrong_training_initialization_or_labels_reject(self):
        for field in ("initialization", "training_inputs"):
            with self.subTest(field=field):
                summary = copy.deepcopy(self.summary)
                if field == "initialization":
                    summary[field]["sha256"] = "0" * 64
                else:
                    summary[field]["consumed_files_sha256"]["annotations/instances_val2017.json"] = "0" * 64
                self.write(self.training / "summary.json", summary)
                with self.assertRaisesRegex(ValueError, "do not bind"):
                    self.compare()

    def test_wrong_candidate_checkpoint_rejects(self):
        (self.training / "aim_yolox_m.pth").write_bytes(b"different checkpoint")
        with self.assertRaisesRegex(ValueError, "do not bind"):
            self.compare()


if __name__ == "__main__":
    unittest.main()
