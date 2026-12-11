"""Synthetic checkpoint loading checks; no detector forward pass or GPU access."""

from collections import OrderedDict
from pathlib import Path
import pickle
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import torch

from worker import vision


RESTORED_METADATA = []


def restore_metadata():
    RESTORED_METADATA.append("restored")
    return "synthetic metadata"


class ObjectMetadata:
    def __reduce__(self):
        return restore_metadata, ()


class CheckpointContractTest(unittest.TestCase):
    def setUp(self):
        self.state = {"model": OrderedDict(weight=torch.ones(1)), "num_classes": 4, "input_size": 960}
        self.model = Mock()
        self.model.to.return_value = self.model
        self.model.eval.return_value = self.model
        self.model.half.return_value = self.model
        self.experiment = SimpleNamespace(num_classes=None, get_model=Mock(return_value=self.model))
        self.get_exp = Mock(return_value=self.experiment)
        modules = {"yolox": SimpleNamespace(), "yolox.exp": SimpleNamespace(get_exp=self.get_exp)}
        self.context = patch.dict(sys.modules, modules)
        self.context.start()
        self.addCleanup(self.context.stop)

    def test_cpu_load_uses_safe_deserialization_and_preserves_model(self):
        with patch.object(vision.torch, "load", return_value=self.state) as load:
            result = vision.load_model(Path("synthetic.pth"), "cpu")
        load.assert_called_once_with(Path("synthetic.pth"), map_location="cpu", weights_only=True)
        self.assertEqual(result, (self.model, 4, 960))
        self.model.load_state_dict.assert_called_once_with(self.state["model"])
        self.model.to.assert_called_once_with("cpu")
        self.model.eval.assert_called_once_with()
        self.model.half.assert_not_called()

    def test_cuda_load_retains_existing_half_precision_behavior(self):
        with patch.object(vision.torch, "load", return_value=self.state):
            self.assertEqual(vision.load_model(Path("synthetic.pth")), (self.model, 4, 960))
        self.model.to.assert_called_once_with("cuda")
        self.model.half.assert_called_once_with()

    def test_invalid_metadata_rejected_before_model_construction(self):
        invalid = [None, [], {}, {"model": {}, "num_classes": 4, "input_size": 960}]
        for field, values in (("num_classes", (None, 3, 5, True, 4.0, "4")),
                              ("input_size", (None, 0, -1, True, 960.0, "960", [960, 960])),
                              ("model", (None, [], "weights", {"weight": [1]}, {1: torch.ones(1)}))):
            invalid.extend({**self.state, field: value} for value in values)
            missing = dict(self.state)
            missing.pop(field)
            invalid.append(missing)
        for state in invalid:
            self.get_exp.reset_mock()
            with self.subTest(state=state), patch.object(vision.torch, "load", return_value=state):
                with self.assertRaises(ValueError):
                    vision.load_model(Path("synthetic.pth"), "cpu")
                self.get_exp.assert_not_called()

    def test_nonfinite_weights_rejected_before_model_construction(self):
        for value in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(value=value), patch.object(vision.torch, "load", return_value={
                **self.state, "model": {"weight": torch.tensor([1.0, value])},
            }):
                with self.assertRaises(ValueError):
                    vision.load_model(Path("synthetic.pth"), "cpu")
                self.get_exp.assert_not_called()

    def test_real_weights_only_file_loads_without_inference(self):
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "synthetic.pth"
            torch.save(self.state, checkpoint)
            self.assertEqual(vision.load_model(checkpoint, "cpu"), (self.model, 4, 960))
        loaded = self.model.load_state_dict.call_args.args[0]
        self.assertTrue(torch.equal(loaded["weight"], self.state["model"]["weight"]))

    def test_object_metadata_is_not_reconstructed_or_unsafely_retried(self):
        RESTORED_METADATA.clear()
        with tempfile.TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "synthetic.pth"
            torch.save({**self.state, "extra": ObjectMetadata()}, checkpoint)
            with self.assertRaises(pickle.UnpicklingError):
                vision.load_model(checkpoint, "cpu")
        self.assertEqual(RESTORED_METADATA, [])
        self.get_exp.assert_not_called()


if __name__ == "__main__":
    unittest.main()
