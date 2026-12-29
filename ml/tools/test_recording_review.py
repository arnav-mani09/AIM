import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from recording_review import build_review, corrected_drafts, digest, main
from recording_tasks import frame_task


class RecordingReviewTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.package, self.drafts, self.frames = [self.root / name for name in ("package", "drafts", "frames")]
        for directory in (self.package, self.drafts, self.frames / "game"):
            directory.mkdir(parents=True)
        (self.frames / "game" / "frame.jpg").write_bytes(b"synthetic-frame")
        self.record = {"filename": "frame.jpg", "sha256": digest(b"synthetic-frame"), "recording_second": 1, "width": 100, "height": 50}
        self.task = frame_task("game", "frame.jpg", 1, "source", self.record["sha256"])
        self.write(self.package / "tasks.json", [self.task])
        self.manifest = {"status": "ready_for_annotation_not_training", "role": "training_development", "source_sha256": "source", "game_id": "game", "frames": [self.record], "tasks_sha256": digest((self.package / "tasks.json").read_bytes())}
        self.write(self.package / "manifest.json", self.manifest)
        self.rectangle = {"id": "p1", "original_width": 100, "original_height": 50, "score": .8, "value": {"x": 1, "y": 2, "width": 3, "height": 4, "rectanglelabels": ["ball"]}}
        self.predicted = [{**copy.deepcopy(self.task), "predictions": [{"result": [self.rectangle]}]}]
        self.publish_drafts()
        self.decision = {"filename": "frame.jpg", "rectangle_id": "p1", "decision": "reject", "reason": "Uniform rather than ball"}
        self.decisions = {"review_type": "model_assisted_partial", "predictions_sha256": self.run["predictions_sha256"], "decisions": [self.decision]}
        self.path = self.root / "decisions.json"

    def write(self, path, value):
        path.write_text(json.dumps(value))

    def publish_drafts(self):
        self.write(self.drafts / "tasks-with-draft-predictions.json", self.predicted)
        self.run = {"status": "drafts_complete_not_ground_truth", "source_sha256": "source", "package_manifest_sha256": digest((self.package / "manifest.json").read_bytes()), "tasks_sha256": digest((self.package / "tasks.json").read_bytes()), "predictions_sha256": digest((self.drafts / "tasks-with-draft-predictions.json").read_bytes())}
        self.write(self.drafts / "run.json", self.run)

    def review(self):
        self.write(self.path, self.decisions)
        return build_review(self.package, self.drafts, self.path, self.frames)

    def test_decisions_preserve_original_evidence_without_becoming_labels(self):
        before = (self.drafts / "tasks-with-draft-predictions.json").read_bytes()
        for decision in ("retain", "reject", "uncertain"):
            self.decision["decision"] = decision
            result = self.review()
            self.assertFalse(result["human_completeness_review"])
            self.assertFalse(result["all_classes_reviewed"])
            self.assertNotIn("annotations", result)
            self.assertEqual(result["decisions"][0]["rectangle"], self.rectangle)
        self.assertEqual(before, (self.drafts / "tasks-with-draft-predictions.json").read_bytes())

    def test_stale_frames_are_rejected(self):
        (self.frames / "game" / "frame.jpg").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.review()

    def test_stale_prediction_bytes_are_rejected(self):
        with (self.drafts / "tasks-with-draft-predictions.json").open("a") as stream:
            stream.write(" ")
        with self.assertRaises(ValueError):
            self.review()

    def test_invalid_decisions_are_rejected(self):
        for key, value in (("rectangle_id", "missing"), ("filename", "other.jpg"), ("decision", "approve_training"), ("reason", " ")):
            with self.subTest(key=key):
                original = copy.deepcopy(self.decision)
                self.decision[key] = value
                with self.assertRaises(ValueError):
                    self.review()
                self.decision.clear()
                self.decision.update(original)

    def test_duplicate_decisions_are_rejected(self):
        self.decisions["decisions"].append(copy.deepcopy(self.decision))
        with self.assertRaises(ValueError):
            self.review()

    def test_ambiguous_rectangle_ids_are_rejected(self):
        self.predicted[0]["predictions"][0]["result"].append(copy.deepcopy(self.rectangle))
        self.publish_drafts()
        self.decisions["predictions_sha256"] = self.run["predictions_sha256"]
        with self.assertRaises(ValueError):
            self.review()

    def test_substituted_draft_context_is_rejected(self):
        self.predicted[0]["data"]["source_recording_second"] = 100
        self.publish_drafts()
        self.decisions["predictions_sha256"] = self.run["predictions_sha256"]
        with self.assertRaises(ValueError):
            self.review()

    def test_partial_review_cannot_claim_human_approval(self):
        self.decisions["review_type"] = "human_complete"
        with self.assertRaises(ValueError):
            self.review()

    def test_annotated_drafts_are_rejected(self):
        self.predicted[0]["annotations"] = [{"result": []}]
        self.publish_drafts()
        self.decisions["predictions_sha256"] = self.run["predictions_sha256"]
        with self.assertRaises(ValueError):
            self.review()

    def test_dimensions_must_match_prepared_frame(self):
        self.rectangle["original_width"] = 200
        self.publish_drafts()
        self.decisions["predictions_sha256"] = self.run["predictions_sha256"]
        with self.assertRaises(ValueError):
            self.review()

    def test_invalid_geometry_is_rejected_even_with_matching_hashes(self):
        self.rectangle["value"]["width"] = -1
        self.publish_drafts()
        self.decisions["predictions_sha256"] = self.run["predictions_sha256"]
        with self.assertRaises(ValueError):
            self.review()

    def test_stale_run_binding_is_rejected(self):
        self.run["source_sha256"] = "other-source"
        self.write(self.drafts / "run.json", self.run)
        with self.assertRaises(ValueError):
            self.review()

    def test_cli_refuses_existing_output(self):
        self.write(self.path, self.decisions)
        output = self.root / "review.json"
        output.write_bytes(b"existing-evidence")
        arguments = ["recording_review", str(self.package), str(self.drafts), str(self.path), str(output), "--frames-root", str(self.frames)]
        with patch("sys.argv", arguments), self.assertRaises(FileExistsError):
            main()
        self.assertEqual(output.read_bytes(), b"existing-evidence")

    def test_corrected_drafts_only_remove_explicit_rejections(self):
        for decision in ("retain", "uncertain", "reject"):
            self.decision["decision"] = decision
            ledger = self.review()
            tasks = corrected_drafts(self.drafts, ledger)
            self.assertNotIn("annotations", tasks[0])
            self.assertEqual(tasks[0]["data"], self.task["data"])
            self.assertFalse(tasks[0]["review_provenance"]["human_completeness_review"])
            self.assertEqual(len(tasks[0]["predictions"][0]["result"]), 0 if decision == "reject" else 1)
            self.assertEqual(tasks[0]["review_provenance"]["uncertain_ids"], ["p1"] if decision == "uncertain" else [])

    def test_corrected_drafts_preserve_unreviewed_boxes(self):
        unreviewed = copy.deepcopy(self.rectangle)
        unreviewed["id"] = "p2"
        self.predicted[0]["predictions"][0]["result"].append(unreviewed)
        self.publish_drafts()
        self.decisions["predictions_sha256"] = self.run["predictions_sha256"]
        tasks = corrected_drafts(self.drafts, self.review())
        self.assertEqual(tasks[0]["predictions"][0]["result"], [unreviewed])

    def test_corrected_drafts_reject_tampered_decisions(self):
        ledger = self.review()
        for field, value in (("frame_sha256", "other"), ("source_recording_second", 50), ("rectangle", {}), ("decision", "approve")):
            changed = copy.deepcopy(ledger)
            changed["decisions"][0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                corrected_drafts(self.drafts, changed)

    def test_relabel_preserves_geometry_without_inventing_confidence(self):
        self.decision.update(decision="relabel", target_label="referee")
        original = (self.drafts / "tasks-with-draft-predictions.json").read_bytes()
        tasks = corrected_drafts(self.drafts, self.review())
        rectangle = tasks[0]["predictions"][0]["result"][0]
        self.assertEqual(rectangle["value"]["rectanglelabels"], ["referee"])
        self.assertNotIn("score", rectangle)
        self.assertEqual(rectangle["value"]["width"], self.rectangle["value"]["width"])
        self.assertEqual(tasks[0]["review_provenance"]["relabeled_ids"], {"p1": "referee"})
        self.assertEqual(original, (self.drafts / "tasks-with-draft-predictions.json").read_bytes())

    def test_relabel_rejects_missing_same_or_unknown_targets(self):
        self.decision["decision"] = "relabel"
        for target in (None, "ball", "coach", ["referee"]):
            self.decision["target_label"] = target
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.review()

    def test_non_relabel_cannot_change_class(self):
        self.decision["target_label"] = "referee"
        with self.assertRaises(ValueError):
            self.review()

    def test_cli_refuses_same_output_paths_before_publication(self):
        self.write(self.path, self.decisions)
        output = self.root / "new.json"
        arguments = ["recording_review", str(self.package), str(self.drafts), str(self.path), str(output), "--frames-root", str(self.frames), "--draft-output", str(output)]
        with patch("sys.argv", arguments), self.assertRaises(FileExistsError):
            main()
        self.assertFalse(output.exists())

    def test_resize_preserves_original_evidence_and_class(self):
        self.decision.update(decision="resize", bounds_pixels=[10, 5, 90, 45])
        original = (self.drafts / "tasks-with-draft-predictions.json").read_bytes()
        ledger = self.review()
        tasks = corrected_drafts(self.drafts, ledger)
        rectangle = tasks[0]["predictions"][0]["result"][0]
        self.assertEqual(rectangle["value"], {"x": 10, "y": 10, "width": 80, "height": 80, "rotation": 0, "rectanglelabels": ["ball"]})
        self.assertNotIn("score", rectangle)
        self.assertEqual(ledger["decisions"][0]["rectangle"], self.rectangle)
        self.assertEqual(tasks[0]["review_provenance"]["resized_ids"], {"p1": [10, 5, 90, 45]})
        self.assertEqual(original, (self.drafts / "tasks-with-draft-predictions.json").read_bytes())

    def test_invalid_resize_bounds_rejected_at_both_boundaries(self):
        self.decision.update(decision="resize", bounds_pixels=[10, 5, 90, 45])
        ledger = self.review()
        for bounds in (None, [1, 2, 3], [0, 0, 101, 50], [-1, 0, 99, 50], [0, 0, 0, 50], [0, 0, 99, 51], [0, 0, float("nan"), 50], [False, 0, 99, 50], [0, 20, 99, 10]):
            self.decision["bounds_pixels"] = bounds
            with self.subTest(bounds=bounds), self.assertRaises(ValueError):
                self.review()
            changed = copy.deepcopy(ledger)
            changed["decisions"][0]["bounds_pixels"] = bounds
            with self.subTest(corrected=bounds), self.assertRaises(ValueError):
                corrected_drafts(self.drafts, changed)

    def test_non_resize_decision_cannot_change_geometry(self):
        self.decision["bounds_pixels"] = [10, 5, 90, 45]
        with self.assertRaises(ValueError):
            self.review()

    def addition(self):
        return {"filename": "frame.jpg", "rectangle_id": "review-added-player-1", "decision": "add", "label": "player", "bounds_pixels": [10, 5, 90, 45], "reason": "Visible player missing from original predictions"}

    def test_addition_is_separate_from_original_evidence_and_has_no_confidence(self):
        self.decisions["additions"] = [self.addition()]
        original = (self.drafts / "tasks-with-draft-predictions.json").read_bytes()
        ledger = self.review()
        tasks = corrected_drafts(self.drafts, ledger, self.package)
        results = tasks[0]["predictions"][0]["result"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["value"]["rectanglelabels"], ["player"])
        self.assertNotIn("score", results[0])
        self.assertIsNone(ledger["decisions"][1]["rectangle"])
        self.assertEqual(tasks[0]["review_provenance"]["added_ids"], ["review-added-player-1"])
        self.assertEqual(original, (self.drafts / "tasks-with-draft-predictions.json").read_bytes())
        self.assertNotIn("annotations", tasks[0])

    def test_invalid_additions_are_rejected(self):
        for field, value in (("rectangle_id", "p1"), ("rectangle_id", "review-added-"), ("filename", "other.jpg"), ("label", "coach"), ("bounds_pixels", [0, 0, 101, 50]), ("reason", ""), ("decision", "retain")):
            addition = self.addition()
            addition[field] = value
            self.decisions["additions"] = [addition]
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.review()

    def test_addition_to_an_empty_prediction_frame_needs_no_fake_existing_decision(self):
        self.predicted[0]["predictions"][0]["result"] = []
        self.publish_drafts()
        self.decisions.update(predictions_sha256=self.run["predictions_sha256"], decisions=[], additions=[self.addition()])
        tasks = corrected_drafts(self.drafts, self.review(), self.package)
        self.assertEqual(len(tasks[0]["predictions"][0]["result"]), 1)
        self.assertFalse(tasks[0]["review_provenance"]["human_completeness_review"])

    def test_duplicate_addition_is_rejected(self):
        self.decisions["additions"] = [self.addition(), self.addition()]
        with self.assertRaises(ValueError):
            self.review()

    def test_tampered_addition_geometry_and_dimensions_are_rejected(self):
        self.decisions["additions"] = [self.addition()]
        ledger = self.review()
        for field, value in (("original_width", 200), ("score", .99), ("value", {})):
            changed = copy.deepcopy(ledger)
            changed["decisions"][1]["added_rectangle"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                corrected_drafts(self.drafts, changed, self.package)

    def test_empty_frame_addition_cannot_redefine_source_dimensions(self):
        self.predicted[0]["predictions"][0]["result"] = []
        self.publish_drafts()
        self.decisions.update(predictions_sha256=self.run["predictions_sha256"], decisions=[], additions=[self.addition()])
        ledger = self.review()
        proposed = ledger["decisions"][0]["added_rectangle"]
        proposed["original_width"] = 200
        proposed["value"].update(x=5, width=40)
        with self.assertRaises(ValueError):
            corrected_drafts(self.drafts, ledger, self.package)

    def test_additions_require_original_source_manifest(self):
        self.decisions["additions"] = [self.addition()]
        ledger = self.review()
        with self.assertRaises(ValueError):
            corrected_drafts(self.drafts, ledger)
        self.manifest["frames"][0]["width"] = 200
        self.write(self.package / "manifest.json", self.manifest)
        with self.assertRaises(ValueError):
            corrected_drafts(self.drafts, ledger, self.package)


if __name__ == "__main__":
    unittest.main()
