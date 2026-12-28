"""Offline checks for the bounded training snapshot; no Modal jobs."""

import copy
from contextlib import nullcontext
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

import run_budget_training_smoke as smoke
from run_budget_training_smoke import prepare_snapshot, sha256
from test_training_contract import DatasetFixture, trainer


class BudgetSnapshotTest(DatasetFixture):
    def test_tiny_negative_roundoff_is_logged_without_changing_source(self):
        document = copy.deepcopy(self.documents["train2017"])
        document["annotations"][0]["bbox"][0] = -8e-15
        path = self.dataset / "annotations/instances_train2017.json"
        path.write_text(json.dumps(document))
        before = sha256(path)
        output = self.root / "snapshot"
        result = prepare_snapshot(self.dataset, output, trainer.validate_training_dataset)
        self.assertEqual(sha256(path), before)
        self.assertEqual(len(result["normalizations"]), 1)
        self.assertEqual(result["normalizations"][0]["before"], -8e-15)
        self.assertEqual(result["normalizations"][0]["after"], 0.0)
        snapshot = json.loads((output / "annotations/instances_train2017.json").read_text())
        self.assertEqual(snapshot["annotations"][0]["bbox"][0], 0.0)
        self.assertEqual(sha256(output / "train2017/frame.jpg"), sha256(self.dataset / "train2017/frame.jpg"))
        self.assertEqual(result["training_inputs"]["provenance_status"], "verified_inventory")

    def test_material_negative_coordinates_still_fail_preflight(self):
        document = copy.deepcopy(self.documents["train2017"])
        document["annotations"][0]["bbox"][0] = -0.01
        (self.dataset / "annotations/instances_train2017.json").write_text(json.dumps(document))
        with self.assertRaisesRegex(ValueError, "invalid bounding box"):
            prepare_snapshot(self.dataset, self.root / "snapshot", trainer.validate_training_dataset)

    def test_existing_snapshot_is_never_overwritten(self):
        output = self.root / "snapshot"
        output.mkdir()
        sentinel = output / "sentinel"
        sentinel.write_text("preserve")
        with self.assertRaisesRegex(ValueError, "already exists"):
            prepare_snapshot(self.dataset, output, Mock())
        self.assertEqual(sentinel.read_text(), "preserve")

    def test_manifested_sources_are_not_reinterpreted_as_legacy(self):
        (self.dataset / "manifest.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "unmanifested"):
            prepare_snapshot(self.dataset, self.root / "snapshot", Mock())


class DatasetDirectoryTest(unittest.TestCase):
    def test_snapshot_path_rejects_traversal_before_copying(self):
        for path in ("../dataset", "datasets/../dataset", "datasets/a/b", "/dataset", None):
            with self.subTest(path=path), self.assertRaises(ValueError):
                trainer.train("synthetic", 2, 4, path)


class LaunchBoundsTest(DatasetFixture):
    def launch(self, fail=False, launch=True, fail_initialization=False):
        subject = MagicMock()
        subject.validate_run_name = trainer.validate_run_name
        subject.validate_training_dataset = trainer.validate_training_dataset
        subject.volume.listdir.return_value = [SimpleNamespace(path="/yolox_m.pth")]
        call = subject.train.with_options.return_value.spawn.return_value
        call.object_id = "synthetic-call"
        if fail:
            call.get.side_effect = TimeoutError("synthetic interruption")
        if fail_initialization:
            subject.app.run.side_effect = TimeoutError("synthetic initialization interruption")
        args = ["smoke", "--name", "synthetic"] + (["--launch"] if launch else [])
        modal = SimpleNamespace(enable_output=lambda: nullcontext())
        with patch.object(smoke, "ML", self.root), patch.object(smoke, "load_trainer", return_value=subject), \
                patch.object(sys, "argv", args), patch.dict(sys.modules, {"modal": modal}), \
                patch("builtins.print"):
            if fail or fail_initialization:
                with self.assertRaises(TimeoutError):
                    smoke.main()
            else:
                smoke.main()
        report = json.loads((self.root / "data/experiments/synthetic/experiment.json").read_text())
        return subject, report

    def test_launch_pins_resources_and_spawns_only_one_call(self):
        subject, report = self.launch()
        subject.train.with_options.assert_called_once_with(
            gpu="L4", cpu=(2, 2), memory=(8192, 8192), timeout=900, retries=0, max_containers=1)
        remote = subject.train.with_options.return_value
        remote.spawn.assert_called_once_with("synthetic", 2, 4, "datasets/synthetic")
        remote.spawn.return_value.get.assert_called_once_with(timeout=1020)
        subject.fetch.assert_called_once_with("synthetic")
        self.assertEqual(report["status"], "completed")
        upload = subject.volume.batch_upload.return_value.__enter__.return_value
        upload.put_directory.assert_called_once()
        upload.put_file.assert_not_called()
        subject.volume.remove_file.assert_not_called()

    def test_interruption_does_not_launch_or_fetch_again(self):
        subject, report = self.launch(fail=True)
        subject.train.with_options.return_value.spawn.assert_called_once()
        subject.fetch.assert_not_called()
        self.assertEqual(report["status"], "failed_or_interrupted")
        subject.train.with_options.return_value.spawn.return_value.cancel.assert_called_once()

    def test_initialization_failure_is_recorded_without_spawning(self):
        subject, report = self.launch(fail_initialization=True)
        subject.train.with_options.return_value.spawn.assert_not_called()
        self.assertEqual(report["status"], "failed_or_interrupted")

    def test_prepare_only_never_initializes_or_launches_app(self):
        subject, report = self.launch(launch=False)
        subject.app.run.assert_not_called()
        subject.train.with_options.assert_not_called()
        subject.volume.batch_upload.assert_not_called()
        self.assertEqual(report["status"], "prepared")

    def test_loader_mounts_single_module_not_entire_ml_package(self):
        with patch.object(smoke.importlib, "import_module", return_value="synthetic") as load, \
                patch.object(sys, "path", list(sys.path)):
            self.assertEqual(smoke.load_trainer(), "synthetic")
            self.assertEqual(sys.path[0], str(smoke.ML))
            load.assert_called_once_with("train_modal")


if __name__ == "__main__":
    unittest.main()
