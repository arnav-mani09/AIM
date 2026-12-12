"""Offline training preflight regressions using only temporary synthetic inputs."""

import ast
from contextlib import ExitStack, nullcontext
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch


modal_stub = types.ModuleType("modal")
modal_stub.App = MagicMock()
modal_stub.App.return_value.function.side_effect = lambda **kwargs: lambda function: function
modal_stub.App.return_value.local_entrypoint.side_effect = lambda **kwargs: lambda function: function
modal_stub.Volume = MagicMock()
modal_stub.Image = MagicMock()
module_path = Path(os.environ.get("TRAINING_CONTRACT_MODULE", Path(__file__).parents[1] / "train_modal.py"))
spec = importlib.util.spec_from_file_location("training_contract_subject", module_path)
trainer = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {"modal": modal_stub}):
    spec.loader.exec_module(trainer)


class DatasetFixture(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.dataset = self.root / "data/dataset"
        (self.dataset / "annotations").mkdir(parents=True)
        self.documents = {}
        for split in ("train2017", "val2017"):
            (self.dataset / split).mkdir()
            (self.dataset / split / "frame.jpg").write_bytes(f"synthetic {split} image bytes".encode())
            self.documents[split] = {
                "categories": [{"id": index, "name": name} for index, name in enumerate(
                    ("ball", "player", "referee", "rim"))],
                "images": [{"id": 1, "file_name": "frame.jpg", "width": 100, "height": 80}],
                "annotations": [{"id": 1, "image_id": 1, "category_id": 0,
                                 "bbox": [10, 20, 30, 40], "area": 1200, "iscrowd": 0}],
            }
        self.save()

    def save(self):
        for split, document in self.documents.items():
            (self.dataset / f"annotations/instances_{split}.json").write_text(json.dumps(document))

    def manifest(self):
        inventory = {str(path.relative_to(self.dataset)): hashlib.sha256(path.read_bytes()).hexdigest()
                     for path in self.dataset.rglob("*") if path.is_file() and path.name != "manifest.json"}
        document = {"schema_version": 1, "files_sha256": inventory}
        self.write_manifest(document)
        return document

    def write_manifest(self, document):
        (self.dataset / "manifest.json").write_text(json.dumps(document))


class PredictValidationIntegrityTests(DatasetFixture):
    def setUp(self):
        super().setUp()
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.torch = types.ModuleType("torch")
        self.state = {"model": {"synthetic": "weights"}, "best_ap": 0.75}
        self.torch.load = MagicMock(return_value=self.state)
        self.torch.save = MagicMock()
        self.torch.from_numpy = MagicMock()
        self.torch.no_grad = MagicMock(side_effect=nullcontext)
        self.cv2 = types.ModuleType("cv2")
        self.cv2.imread = MagicMock(return_value=types.SimpleNamespace(shape=(80, 100, 3)))
        self.model = MagicMock()
        self.model.cuda.return_value = self.model
        self.model.eval.return_value = self.model
        self.exp = types.SimpleNamespace(num_classes=4, get_model=lambda: self.model)
        augment = types.ModuleType("yolox.data.data_augment")
        augment.ValTransform = MagicMock(return_value=MagicMock(return_value=("synthetic tensor", None)))
        self.utils = types.ModuleType("yolox.utils")
        self.detections = MagicMock()
        self.detections.cpu.return_value.tolist.return_value = [[9.6, 19.2, 38.4, 57.6, 0.8, 0.5, 0]]
        self.utils.postprocess = MagicMock(return_value=[self.detections])
        exp_module = types.ModuleType("yolox.exp")
        exp_module.get_exp = MagicMock(return_value=self.exp)
        self.stack.enter_context(patch.dict(sys.modules, {
            "torch": self.torch, "cv2": self.cv2, "yolox.data.data_augment": augment,
            "yolox.utils": self.utils, "yolox.exp": exp_module}))
        self.checkpoint = self.root / "run" / "best_ckpt.pth"

    def predict(self):
        return trainer.predict_val(self.checkpoint, self.dataset)

    def test_valid_outputs_keep_scores_geometry_and_weights_contract(self):
        result = self.predict()
        self.assertEqual(result["best_ap"], 0.75)
        self.assertEqual(result["predictions"][0]["category_id"], 0)
        self.assertAlmostEqual(result["predictions"][0]["score"], 0.4)
        for actual, expected in zip(result["predictions"][0]["bbox"], [1, 2, 3, 4]):
            self.assertAlmostEqual(actual, expected)
        self.torch.save.assert_called_once_with({"model": self.state["model"], "num_classes": 4,
                                                "input_size": trainer.INPUT_SIZE},
                                               self.checkpoint.parent / "aim_yolox_m.pth")

    def test_validation_failure_does_not_publish_weights(self):
        self.utils.postprocess.side_effect = RuntimeError("synthetic validation failure")
        with self.assertRaisesRegex(RuntimeError, "synthetic validation failure"):
            self.predict()
        self.torch.save.assert_not_called()

    def test_unreadable_or_mismatched_images_fail_before_model_execution(self):
        for image in (None, types.SimpleNamespace(shape=(80, 99, 3)),
                      types.SimpleNamespace(shape=(80, 100)), types.SimpleNamespace(shape=(80, 100, 4))):
            with self.subTest(image=image):
                self.cv2.imread.return_value = image
                with self.assertRaises(ValueError):
                    self.predict()
                self.model.assert_not_called()
                self.torch.save.assert_not_called()

    def test_invalid_detection_rows_cannot_publish_predictions_or_weights(self):
        original = [0, 0, 10, 10, 0.8, 0.5, 0]
        invalid = [[0, 0], [*original, 1]]
        for index, value in ((0, float("nan")), (1, float("inf")), (2, 0), (3, -1),
                             (4, -0.1), (4, 1.1), (5, float("nan")), (5, 1.1),
                             (6, 0.5), (6, -1), (6, 4), (6, True)):
            row = original.copy()
            row[index] = value
            invalid.append(row)
        for row in invalid:
            with self.subTest(row=row):
                self.detections.cpu.return_value.tolist.return_value = [row]
                with self.assertRaises(ValueError):
                    self.predict()
                self.torch.save.assert_not_called()

    def test_batch_cardinality_is_not_silently_truncated(self):
        for batch in ([], [None, None]):
            with self.subTest(batch=batch):
                self.utils.postprocess.return_value = batch
                with self.assertRaises(ValueError):
                    self.predict()
                self.torch.save.assert_not_called()

    def test_late_image_failure_does_not_publish_partial_validation(self):
        self.documents["val2017"]["images"].append({"id": 2, "file_name": "second.jpg", "width": 100, "height": 80})
        self.save()
        self.cv2.imread.side_effect = [types.SimpleNamespace(shape=(80, 100, 3)), None]
        with self.assertRaises(ValueError):
            self.predict()
        self.assertEqual(self.model.call_count, 1)
        self.torch.save.assert_not_called()

    def test_nonsequence_detection_payload_is_rejected(self):
        for rows in (None, 1, {"box": [0, 0, 10, 10]}):
            with self.subTest(rows=rows):
                self.detections.cpu.return_value.tolist.return_value = rows
                with self.assertRaises(ValueError):
                    self.predict()
                self.torch.save.assert_not_called()

    def test_missing_or_invalid_ap_is_not_reported_as_zero(self):
        for value in (None, float("nan"), float("inf"), -0.1, 1.1, True, "0.5"):
            with self.subTest(value=value):
                self.state["best_ap"] = value
                with self.assertRaises(ValueError):
                    self.predict()
                self.torch.save.assert_not_called()
        del self.state["best_ap"]
        with self.assertRaises(ValueError):
            self.predict()
        self.torch.save.assert_not_called()

    def test_empty_predictions_and_zero_ap_remain_valid(self):
        self.state["best_ap"] = 0.0
        self.utils.postprocess.return_value = [None]
        self.assertEqual(self.predict(), {"predictions": [], "best_ap": 0.0})
        self.torch.save.assert_called_once()


class FetchArtifactSafetyTests(DatasetFixture):
    files = ("aim_yolox_m.pth", "val_predictions.json", "train_log.txt", "summary.json")

    def setUp(self):
        super().setUp()
        self.output = self.root / "runs" / "safe-run"
        self.output.mkdir(parents=True)
        self.original = {name: f"existing {name}".encode() for name in self.files}
        for name, contents in self.original.items():
            (self.output / name).write_bytes(contents)
        self.remote = {"aim_yolox_m.pth": b"synthetic new weights", "val_predictions.json": b"[]",
                       "train_log.txt": b"synthetic log", "summary.json": b'{"best_ap": 0.75}'}

    def fetch(self, reader):
        with patch.object(trainer, "ML", self.root), patch.object(trainer, "volume") as volume:
            volume.read_file.side_effect = reader
            trainer.fetch("safe-run")

    def assert_originals_preserved(self):
        self.assertEqual({name: (self.output / name).read_bytes() for name in self.files}, self.original)
        self.assertEqual(sorted(path.name for path in self.output.parent.iterdir()), ["safe-run"])

    def test_interrupted_weight_stream_preserves_previous_checkpoint(self):
        def interrupted(path):
            yield b"partial checkpoint"
            raise OSError("synthetic interrupted download")

        with self.assertRaisesRegex(OSError, "synthetic interrupted download"):
            self.fetch(interrupted)
        self.assert_originals_preserved()

    def test_later_download_failure_preserves_entire_previous_run(self):
        def read(path):
            name = Path(path).name
            if name == "summary.json":
                raise OSError("synthetic unavailable summary")
            yield self.remote[name]

        with self.assertRaisesRegex(OSError, "synthetic unavailable summary"):
            self.fetch(read)
        self.assert_originals_preserved()

    def test_invalid_summary_preserves_previous_run(self):
        for summary in (b"invalid json", b"{}"):
            with self.subTest(summary=summary):
                self.remote["summary.json"] = summary
                with self.assertRaises((json.JSONDecodeError, KeyError)):
                    self.fetch(lambda path: iter([self.remote[Path(path).name]]))
                self.assert_originals_preserved()

    def test_successful_fetch_publishes_complete_chunked_files(self):
        def read(path):
            contents = self.remote[Path(path).name]
            yield contents[:3]
            yield contents[3:]

        with patch("builtins.print") as print_output:
            self.fetch(read)
        self.assertEqual({name: (self.output / name).read_bytes() for name in self.files}, self.remote)
        self.assertEqual(sorted(path.name for path in self.output.parent.iterdir()), ["safe-run"])
        self.assertIn("0.75", print_output.call_args_list[0].args[0])


class RunArgumentSafetyTests(DatasetFixture):
    invalid_names = ("", ".", "..", "../dataset", "/tmp/run", "nested/run", "nested\\run",
                     'run"\nraise RuntimeError("injected")\n#', "run\n", "a" * 101, None, 12)

    def test_local_launch_rejects_names_before_dataset_or_volume_access(self):
        for name in self.invalid_names:
            with self.subTest(name=name), patch.object(trainer, "volume") as volume, \
                    patch.object(trainer, "validate_training_dataset") as validate:
                with self.assertRaises(ValueError):
                    trainer.main(name=name)
                validate.assert_not_called()
                self.assertEqual(volume.mock_calls, [])

    def test_remote_launch_rejects_names_before_copy_or_deletion(self):
        for name in self.invalid_names:
            with self.subTest(name=name), patch.object(trainer, "TemporaryDirectory") as temporary, \
                    patch("shutil.rmtree") as remove, patch("shutil.copytree") as copytree:
                with self.assertRaises(ValueError):
                    trainer.train(name, 2, 8)
                temporary.assert_not_called()
                copytree.assert_not_called()
                remove.assert_not_called()

    def test_fetch_rejects_names_before_local_files_or_volume_reads(self):
        for name in self.invalid_names:
            with self.subTest(name=name), patch.object(trainer, "ML") as root, \
                    patch.object(trainer, "volume") as volume, patch("builtins.open") as open_file:
                with self.assertRaises(ValueError):
                    trainer.fetch(name)
                self.assertEqual(root.mock_calls, [])
                open_file.assert_not_called()
                self.assertEqual(volume.mock_calls, [])

    def test_fetch_only_rejects_names_before_delegating(self):
        with patch.object(trainer, "fetch") as fetch:
            with self.assertRaises(ValueError):
                trainer.main(name="../other", fetch_only=True)
            fetch.assert_not_called()

    def test_invalid_training_sizes_rejected_before_local_side_effects(self):
        for field in ("epochs", "batch"):
            for value in (0, -1, True, False, 1.5, "2", None):
                with self.subTest(field=field, value=value), patch.object(trainer, "volume") as volume, \
                        patch.object(trainer, "validate_training_dataset") as validate:
                    with self.assertRaises(ValueError):
                        trainer.main(**{field: value})
                    validate.assert_not_called()
                    self.assertEqual(volume.mock_calls, [])

    def test_invalid_training_sizes_rejected_before_remote_side_effects(self):
        for field in ("epochs", "batch"):
            for value in (0, -1, True, False, 1.5, "2", None):
                arguments = {"name": "safe-run", "epochs": 2, "batch": 8, field: value}
                with self.subTest(field=field, value=value), patch.object(trainer, "TemporaryDirectory") as temporary:
                    with self.assertRaises(ValueError):
                        trainer.train(**arguments)
                    temporary.assert_not_called()

    def test_remote_escape_cannot_remove_existing_dataset(self):
        (self.root / "runs").mkdir()
        target = self.root / "dataset"
        target.mkdir()
        sentinel = target / "preserve.txt"
        sentinel.write_text("existing data")
        with patch.object(trainer, "VOL", self.root), patch("shutil.copytree"), \
                patch.object(trainer, "validate_training_dataset", return_value={}), \
                patch("shutil.rmtree", side_effect=AssertionError("escaped deletion reached")) as remove:
            with self.assertRaises(ValueError):
                trainer.train("../dataset", 2, 8)
            remove.assert_not_called()
        self.assertEqual(sentinel.read_text(), "existing data")

    def test_valid_names_and_launch_sizes_preserve_experiment_generation(self):
        for name in ("v1", "legacy-run", "run.v2_2026-12-10", "A" * 100):
            with self.subTest(name=name):
                trainer.validate_launch_arguments(name, 100, 8)
                ast.parse(trainer.EXP_TEMPLATE.format(name=name, runs="/vol/runs",
                          data="/tmp/dataset", size=960, epochs=100))
                self.assertEqual(Path(name).name, name)

    def test_fetch_only_ignores_unused_training_sizes(self):
        with patch.object(trainer, "fetch") as fetch, patch.object(trainer, "volume") as volume:
            trainer.main(name="legacy-run", epochs=0, batch=None, fetch_only=True)
            fetch.assert_called_once_with("legacy-run")
            self.assertEqual(volume.mock_calls, [])


class LaunchRejectionTests(DatasetFixture):
    def reject_before_modal(self):
        self.save()
        volume = MagicMock()
        volume.listdir.return_value = []
        volume.batch_upload.side_effect = AssertionError("attempted upload before rejection")
        with patch.object(trainer, "ML", self.root), patch.object(trainer, "volume", volume):
            with self.assertRaises((ValueError, FileNotFoundError)):
                trainer.main()
        volume.remove_file.assert_not_called()
        volume.listdir.assert_not_called()
        volume.batch_upload.assert_not_called()

    def test_reordered_class_meanings_rejected_before_upload(self):
        categories = self.documents["train2017"]["categories"]
        categories[0]["name"], categories[1]["name"] = categories[1]["name"], categories[0]["name"]
        self.reject_before_modal()

    def test_one_based_categories_rejected_before_upload(self):
        for document in self.documents.values():
            for category in document["categories"]:
                category["id"] += 1
            document["annotations"][0]["category_id"] = 1
        self.reject_before_modal()

    def test_val_class_mapping_mismatch_rejected(self):
        self.documents["val2017"]["categories"][3]["name"] = "coach"
        self.reject_before_modal()

    def test_missing_validation_annotations_rejected(self):
        self.save()
        (self.dataset / "annotations/instances_val2017.json").unlink()
        with patch.object(self, "save"):
            self.reject_before_modal()

    def test_empty_validation_split_rejected(self):
        self.documents["val2017"]["images"] = []
        self.documents["val2017"]["annotations"] = []
        self.reject_before_modal()

    def test_duplicate_image_id_rejected(self):
        self.documents["train2017"]["images"] *= 2
        self.reject_before_modal()

    def test_dangling_annotation_rejected(self):
        self.documents["val2017"]["annotations"][0]["image_id"] = 99
        self.reject_before_modal()

    def test_nonfinite_box_rejected(self):
        self.documents["val2017"]["annotations"][0]["bbox"][0] = float("nan")
        self.reject_before_modal()

    def test_out_of_frame_box_rejected(self):
        self.documents["train2017"]["annotations"][0]["bbox"][2] = 100
        self.reject_before_modal()

    def test_image_traversal_rejected(self):
        self.documents["train2017"]["images"][0]["file_name"] = "../outside.jpg"
        self.reject_before_modal()

    def test_image_symlink_escape_rejected(self):
        outside = self.root / "outside.jpg"
        outside.write_bytes(b"outside fixture")
        image = self.dataset / "train2017/frame.jpg"
        image.unlink()
        image.symlink_to(outside)
        self.reject_before_modal()

    def test_missing_image_rejected(self):
        (self.dataset / "val2017/frame.jpg").unlink()
        self.reject_before_modal()

    def test_exact_cross_split_image_leakage_rejected(self):
        (self.dataset / "val2017/frame.jpg").write_bytes((self.dataset / "train2017/frame.jpg").read_bytes())
        self.reject_before_modal()

    def test_manifest_image_tampering_rejected(self):
        self.manifest()
        (self.dataset / "train2017/frame.jpg").write_bytes(b"changed bytes")
        self.reject_before_modal()

    def test_manifest_annotation_tampering_rejected(self):
        self.manifest()
        self.documents["train2017"]["annotations"][0]["bbox"][0] = 11
        self.reject_before_modal()

    def test_incomplete_manifest_rejected(self):
        manifest = self.manifest()
        del manifest["files_sha256"]["train2017/frame.jpg"]
        self.write_manifest(manifest)
        self.reject_before_modal()

    def test_manifest_traversal_rejected(self):
        manifest = self.manifest()
        manifest["files_sha256"]["../outside"] = "0" * 64
        self.write_manifest(manifest)
        self.reject_before_modal()


class ContractTests(DatasetFixture):
    def validate(self):
        return trainer.validate_training_dataset(self.dataset)

    def test_legacy_dataset_is_not_given_fabricated_manifest(self):
        result = self.validate()
        self.assertEqual(result["provenance_status"], "legacy_unmanifested")
        self.assertIsNone(result["manifest_sha256"])
        self.assertEqual(len(result["consumed_files_sha256"]), 4)

    def test_valid_manifest_binds_consumed_inputs(self):
        self.manifest()
        result = self.validate()
        self.assertEqual(result["provenance_status"], "verified_inventory")
        self.assertEqual(result["manifest_sha256"], hashlib.sha256(
            (self.dataset / "manifest.json").read_bytes()).hexdigest())

    def test_manifest_provenance_files_also_verified(self):
        (self.dataset / "source_tasks.json").write_text("[]")
        self.manifest()
        (self.dataset / "source_tasks.json").write_text("[1]")
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.validate()

    def test_category_array_order_does_not_change_mapping(self):
        for document in self.documents.values():
            document["categories"].reverse()
        self.save()
        self.assertEqual(self.validate()["classes"], ["ball", "player", "referee", "rim"])

    def test_empty_annotation_list_keeps_negative_frames(self):
        self.documents["train2017"]["annotations"] = []
        self.save()
        self.assertEqual(self.validate()["counts"]["train2017"]["annotations"], 0)

    def test_metadata_limit(self):
        with patch.object(trainer, "MAX_METADATA_BYTES", 10):
            with self.assertRaisesRegex(ValueError, "metadata exceeds"):
                self.validate()

    def test_file_limit(self):
        with patch.object(trainer, "MAX_FILE_BYTES", 10):
            with self.assertRaisesRegex(ValueError, "file exceeds"):
                self.validate()

    def test_total_byte_budget(self):
        with patch.object(trainer, "MAX_DATASET_BYTES", 10):
            with self.assertRaisesRegex(ValueError, "byte budget"):
                self.validate()

    def test_record_limit(self):
        with patch.object(trainer, "MAX_RECORDS", 0):
            with self.assertRaisesRegex(ValueError, "oversized"):
                self.validate()

    def test_duplicate_json_keys_rejected(self):
        path = self.dataset / "annotations/instances_train2017.json"
        path.write_text('{"images": [], "images": []}')
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            self.validate()

    def test_duplicate_category_id_rejected(self):
        self.documents["train2017"]["categories"][1] = copy.deepcopy(
            self.documents["train2017"]["categories"][0])
        self.save()
        with self.assertRaisesRegex(ValueError, "class IDs"):
            self.validate()

    def test_fetch_only_bypasses_dataset_and_checkpoint_validation(self):
        with patch.object(trainer, "fetch") as fetch, patch.object(
                trainer, "validate_training_dataset", side_effect=AssertionError("unexpected validation")):
            trainer.main(name="legacy-run", fetch_only=True)
        fetch.assert_called_once_with("legacy-run")

    def test_valid_legacy_and_manifested_launch_arguments_preserved(self):
        exceptions = types.ModuleType("grpclib.exceptions")
        exceptions.StreamTerminatedError = type("StreamTerminatedError", (Exception,), {})
        for manifested in (False, True):
            with self.subTest(manifested=manifested):
                if manifested:
                    self.manifest()
                volume, training = MagicMock(), MagicMock()
                volume.listdir.return_value = []
                with patch.dict(sys.modules, {"grpclib.exceptions": exceptions}), patch.multiple(
                        trainer, ML=self.root, volume=volume, train=training), patch.object(
                            trainer, "fetch") as fetch:
                    trainer.main(name="synthetic", epochs=2, batch=8)
                training.spawn.assert_called_once_with("synthetic", 2, 8)
                volume.batch_upload.return_value.__enter__.return_value.put_directory.assert_called_once_with(
                    str(self.dataset), "/dataset")
                fetch.assert_called_once_with("synthetic")

    def test_remote_rechecks_copy_before_removing_existing_run(self):
        volume_root = self.root / "volume"
        output = volume_root / "runs/synthetic"
        output.mkdir(parents=True)
        sentinel = output / "sentinel.txt"
        sentinel.write_text("preserve")
        with patch.object(trainer, "VOL", volume_root), patch("shutil.copytree"), patch.object(
                trainer, "validate_training_dataset", side_effect=ValueError("invalid copy")) as validate, patch.object(
                    trainer.subprocess, "Popen") as process:
            with self.assertRaisesRegex(ValueError, "invalid copy"):
                trainer.train("synthetic", 2, 8)
        validate.assert_called_once()
        self.assertEqual(validate.call_args.args[0].name, "dataset")
        self.assertTrue(validate.call_args.args[0].parent.name.startswith("aim-dataset-"))
        process.assert_not_called()
        self.assertEqual(sentinel.read_text(), "preserve")

    def test_remote_copies_are_isolated_and_removed_after_rejection(self):
        volume_root = self.root / "volume"
        volume_root.mkdir()
        import shutil
        shutil.copytree(self.dataset, volume_root / "dataset")
        copies = []

        def reject_copy(data):
            self.assertEqual((data / "train2017/frame.jpg").read_bytes(),
                             (self.dataset / "train2017/frame.jpg").read_bytes())
            self.assertFalse((data / "stale.txt").exists())
            (data / "stale.txt").write_text("previous invocation")
            copies.append(data)
            raise ValueError("rejected fixture")

        with patch.object(trainer, "VOL", volume_root), patch.object(
                trainer, "Path", side_effect=lambda value: self.root / "legacy-copy"
                if str(value) == "/tmp/dataset" else Path(value)), patch.object(
                trainer, "validate_training_dataset", side_effect=reject_copy), patch.object(
                    trainer.subprocess, "Popen") as process:
            for _ in range(2):
                with self.assertRaisesRegex(ValueError, "rejected fixture"):
                    trainer.train("synthetic", 2, 8)
        process.assert_not_called()
        self.assertEqual(len(set(copies)), 2)
        self.assertTrue(all(not path.exists() for path in copies))

    def test_remote_success_records_inputs_before_cleaning_copy(self):
        import shutil
        volume_root = self.root / "volume"
        volume_root.mkdir()
        shutil.copytree(self.dataset, volume_root / "dataset")
        output = volume_root / "runs/synthetic"
        copies = []

        def launch(*args, **kwargs):
            output.mkdir(parents=True)
            (output / "best_ckpt.pth").write_bytes(b"synthetic checkpoint")
            process = MagicMock()
            process.stdout = ["synthetic training log\n"]
            process.wait.return_value = 0
            return process

        def predict(checkpoint, data):
            self.assertEqual(checkpoint, output / "best_ckpt.pth")
            self.assertTrue((data / "train2017/frame.jpg").is_file())
            copies.append(data)
            return {"predictions": [], "best_ap": 0.25}

        volume = MagicMock()
        with patch.multiple(trainer, VOL=volume_root, volume=volume), patch.object(
                trainer, "Path", side_effect=lambda value: self.root / "experiment.py"
                if str(value) == "/tmp/aim_exp.py" else Path(value)), patch.object(
                    trainer.subprocess, "Popen", side_effect=launch), patch.object(
                        trainer, "predict_val", side_effect=predict):
            trainer.train("synthetic", 2, 8)
        summary = json.loads((output / "summary.json").read_bytes())
        self.assertEqual(summary["best_ap"], 0.25)
        self.assertEqual(summary["training_inputs"], trainer.validate_training_dataset(self.dataset))
        volume.commit.assert_called_once()
        self.assertEqual(len(copies), 1)
        self.assertFalse(copies[0].exists())


if __name__ == "__main__":
    unittest.main()
