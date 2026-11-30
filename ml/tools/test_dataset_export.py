"""Offline exporter regressions; every image and dataset lives in a TemporaryDirectory."""

import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image
import yaml

import export_dataset as exporter

if os.environ.get("DATASET_EXPORT_MODULE"):
    spec = importlib.util.spec_from_file_location("legacy_exporter", os.environ["DATASET_EXPORT_MODULE"])
    exporter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(exporter)


class DatasetExportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.frames = self.root / "frames"
        self.output = self.root / "dataset"
        self.names = {0: "ball", 1: "player", 2: "referee", 3: "rim"}
        self.games = [{"id": "game-a", "split": "train"}, {"id": "game-b", "split": "eval"}]
        self.tasks = [self.task(1, "game-a", "red"), self.task(2, "game-b", "blue")]

    def task(self, task_id, game, color):
        path = self.frames / game / "t00001.0.jpg"
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (100, 80), color).save(path)
        return {"id": task_id, "data": {"image": f"/data/local-files/?d=frames/{game}/{path.name}"},
                "annotations": [{"id": 100 + task_id, "result": [{"id": "box-a", "type": "rectanglelabels",
                    "original_width": 100, "original_height": 80,
                    "value": {"x": 10, "y": 20, "width": 30, "height": 40,
                              "rotation": 0, "rectanglelabels": ["ball"]}}]}]}

    def export(self, reviewed=(), excluded=()):
        if hasattr(exporter, "export_dataset"):
            return exporter.export_dataset(self.tasks, self.names, self.games, excluded,
                                           self.frames, self.output, reviewed)
        for name, value in (("classes.yaml", {"names": self.names}),
                            ("games.yaml", {"games": self.games}),
                            ("exclude_frames.yaml", {"exclude": list(excluded)})):
            (self.root / name).write_text(yaml.safe_dump(value))
        session = Mock()
        session.get.side_effect = [Mock(json=lambda: [{"title": exporter.PROJECT_TITLE, "id": 1}]),
                                   Mock(json=lambda: self.tasks)]
        with patch.multiple(exporter, ML=self.root, FRAMES=self.frames, OUT=self.output), \
                patch.object(exporter, "login", return_value=session):
            return exporter.main()

    def reject(self, pattern, reviewed=()):
        with self.assertRaisesRegex(ValueError, pattern):
            self.export(reviewed)
        self.assertFalse(self.output.exists())

    def box(self):
        return self.tasks[0]["annotations"][0]["result"][0]

    def snapshot(self):
        return {str(path.relative_to(self.output)): path.read_bytes()
                for path in self.output.rglob("*") if path.is_file()}

    def test_valid_coco_yolo_and_manifest_hashes(self):
        self.export()
        coco = json.loads((self.output / "annotations/instances_train2017.json").read_text())
        self.assertEqual(coco["annotations"][0]["bbox"], [10, 16, 30, 32])
        self.assertEqual((self.output / "labels/train2017/game-a__t00001.0.txt").read_text(),
                         "0 0.25 0.4 0.3 0.4\n")
        manifest = json.loads((self.output / "manifest.json").read_text())
        for name, expected in manifest["files_sha256"].items():
            self.assertEqual(hashlib.sha256((self.output / name).read_bytes()).hexdigest(), expected)
        self.assertEqual(manifest["images"][0]["annotation_id"], 101)
        self.assertEqual(manifest["images"][0]["source"], "game-a/t00001.0.jpg")

    def test_existing_output_never_deleted(self):
        self.output.mkdir()
        sentinel = self.output / "frozen.txt"
        sentinel.write_text("preserve")
        with self.assertRaises(FileExistsError):
            self.export()
        self.assertEqual(sentinel.read_text(), "preserve")

    def test_mixed_game_refused(self):
        self.games[0].update(split="mixed", eval_after_seconds=100)
        self.reject("split must")

    def test_source_alias_cannot_cross_splits(self):
        self.games[0]["file"] = "synthetic/../same.mp4"
        self.games[1]["file"] = "same.mp4"
        self.reject("crosses splits")

    def test_group_alias_cannot_cross_splits(self):
        for game in self.games:
            game["group_id"] = "same-fixture"
        self.reject("crosses splits")

    def test_exact_image_duplicate_cannot_cross_splits(self):
        (self.frames / "game-b/t00001.0.jpg").write_bytes((self.frames / "game-a/t00001.0.jpg").read_bytes())
        self.reject("identical image bytes")

    def test_duplicate_game_id_refused(self):
        self.games.append(copy.deepcopy(self.games[0]))
        self.reject("Duplicate game")

    def test_duplicate_task_id_refused(self):
        self.tasks[1]["id"] = 1
        self.reject("duplicate task")

    def test_duplicate_source_refused(self):
        self.tasks[1]["data"] = copy.deepcopy(self.tasks[0]["data"])
        self.reject("duplicate frame")

    def test_missing_results_are_not_negatives(self):
        del self.tasks[0]["annotations"][0]["result"]
        self.reject("missing annotation")

    def test_unsupported_results_are_not_negatives(self):
        self.box()["type"] = "choices"
        self.reject("unsupported annotation")

    def test_empty_results_require_review(self):
        self.tasks[0]["annotations"][0]["result"] = []
        self.reject("reviewed-negative")

    def test_reviewed_negative_preserved_and_bound(self):
        self.tasks[0]["annotations"][0]["result"] = []
        self.export(reviewed=[1])
        self.assertEqual((self.output / "labels/train2017/game-a__t00001.0.txt").read_bytes(), b"")
        manifest = json.loads((self.output / "manifest.json").read_text())
        self.assertEqual(manifest["reviewed_negative_task_ids"], [1])
        self.assertTrue(manifest["images"][0]["reviewed_negative"])

    def test_unused_negative_approval_refused(self):
        self.reject("Unused reviewed-negative", reviewed=[999])

    def test_boxed_task_cannot_be_approved_negative(self):
        self.reject("negative has boxes", reviewed=[1])

    def test_skipped_predictions_never_become_labels(self):
        self.tasks[0]["predictions"] = self.tasks[0]["annotations"]
        self.tasks[0]["annotations"] = []
        self.export()
        coco = json.loads((self.output / "annotations/instances_train2017.json").read_text())
        self.assertEqual(coco["images"], [])

    def test_cancelled_submission_never_becomes_negative(self):
        self.tasks[0]["annotations"][0].update(was_cancelled=True, result=[])
        self.export()
        coco = json.loads((self.output / "annotations/instances_train2017.json").read_text())
        self.assertEqual(coco["images"], [])

    def test_excluded_task_never_decoded(self):
        (self.frames / "game-a/t00001.0.jpg").write_bytes(b"excluded corrupt image")
        self.export(excluded=[1])
        coco = json.loads((self.output / "annotations/instances_train2017.json").read_text())
        self.assertEqual(coco["images"], [])

    def test_late_failure_leaves_no_partial_dataset(self):
        self.tasks[1]["annotations"][0]["result"][0]["value"]["width"] = 0
        self.reject("non-positive")

    def test_write_failure_cleans_only_new_output(self):
        sentinel = self.root / "unrelated.txt"
        sentinel.write_text("preserve")
        with patch.object(Path, "write_bytes", side_effect=OSError("synthetic disk failure")):
            with self.assertRaisesRegex(OSError, "synthetic disk failure"):
                self.export()
        self.assertFalse(self.output.exists())
        self.assertEqual(sentinel.read_text(), "preserve")

    def test_ambiguous_annotations_refused_independent_of_order(self):
        self.tasks[0]["annotations"].append(copy.deepcopy(self.tasks[0]["annotations"][0]))
        self.reject("ambiguous")

    def test_bad_coordinates_refused(self):
        for change in ({"x": -1}, {"width": 0}, {"height": -1}, {"x": 90},
                       {"y": 90}, {"x": float("nan")}, {"width": float("inf")}, {"x": True}):
            with self.subTest(change=change):
                original = self.box()["value"].copy()
                self.box()["value"].update(change)
                self.reject("coordinates|outside image|JSON compliant")
                self.box()["value"] = original

    def test_rotated_box_refused(self):
        self.box()["value"]["rotation"] = 10
        self.reject("rotated")

    def test_tiny_positive_yolo_width_does_not_round_to_zero(self):
        self.box()["value"]["width"] = 0.0000001
        self.export()
        values = (self.output / "labels/train2017/game-a__t00001.0.txt").read_text().split()
        self.assertGreater(float(values[3]), 0)

    def test_dimensions_checked_on_every_box(self):
        self.tasks[0]["annotations"][0]["result"].append(copy.deepcopy(self.box()))
        self.tasks[0]["annotations"][0]["result"][1]["original_width"] = 200
        self.reject("dimensions disagree")

    def test_corrupt_image_with_boxes_refused_before_output(self):
        (self.frames / "game-a/t00001.0.jpg").write_bytes(b"not an image")
        with self.assertRaises(OSError):
            self.export()
        self.assertFalse(self.output.exists())

    def test_class_mapping_reorder_refused(self):
        self.names[0], self.names[1] = self.names[1], self.names[0]
        self.reject("Class IDs")

    def test_multi_class_box_refused(self):
        self.box()["value"]["rectanglelabels"].append("player")
        self.reject("exactly one known class")

    def test_unknown_class_refused(self):
        self.box()["value"]["rectanglelabels"] = ["coach"]
        self.reject("exactly one known class")

    def test_path_traversal_refused(self):
        self.tasks[0]["data"]["image"] = "/data/local-files/?d=frames/game-a/../outside.jpg"
        self.reject("unsafe frame path")

    def test_symlink_outside_frames_refused(self):
        source = self.frames / "game-a/t00001.0.jpg"
        outside = self.root / "outside.jpg"
        outside.write_bytes(source.read_bytes())
        source.unlink()
        source.symlink_to(outside)
        self.reject("escapes source")

    def test_unknown_game_refused(self):
        self.games = self.games[1:]
        self.reject("unknown game")

    def test_url_encoded_source_supported(self):
        self.tasks[0]["data"]["image"] = "/data/local-files/?other=1&d=frames%2Fgame-a%2Ft00001.0.jpg"
        self.export()
        self.assertTrue((self.output / "train2017/game-a__t00001.0.jpg").exists())

    def test_order_does_not_change_training_files(self):
        second = copy.deepcopy(self.box())
        second["id"] = "box-b"
        second["value"]["rectanglelabels"] = ["rim"]
        self.tasks[0]["annotations"][0]["result"].append(second)
        self.export()
        before = self.snapshot()
        self.output = self.root / "repeat"
        self.tasks.reverse()
        self.tasks[1]["annotations"][0]["result"].reverse()
        self.names = dict(reversed(list(self.names.items())))
        self.export()
        after = self.snapshot()
        for name in before:
            if name.startswith(("annotations/", "labels/", "train2017/", "val2017/")):
                self.assertEqual(before[name], after[name], name)

    def test_identical_snapshot_has_identical_manifest(self):
        self.export()
        before = self.snapshot()
        self.output = self.root / "repeat"
        self.tasks.reverse()
        self.export()
        self.assertEqual(before, self.snapshot())


if __name__ == "__main__":
    unittest.main()
