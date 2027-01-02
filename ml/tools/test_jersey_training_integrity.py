"""CPU loss arithmetic and loader setup only; no model construction or training."""

import ast
import contextlib
import inspect
import io
import pickle
import random
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import torch
import torch.nn.functional as F

try:
    from . import jersey_model
except ImportError:
    import jersey_model


class JerseyTrainingIntegrityTest(unittest.TestCase):
    def training_entry_randomness(self, entry, initial_seed):
        tree = ast.parse(Path(jersey_model.__file__).read_text())
        function = next(node for node in ast.walk(tree)
                        if isinstance(node, ast.FunctionDef) and node.name == entry)
        function.decorator_list = []
        boundary = next(index for index, node in enumerate(function.body)
                        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                        and isinstance(node.value.func, ast.Name) and node.value.func.id == 'train_model')
        function.body = function.body[:boundary + 1] + [ast.Return(value=ast.Name(id='model', ctx=ast.Load()))]
        module = ast.fix_missing_locations(ast.Module(body=[function], type_ignores=[]))
        data = [(b'synthetic-not-decoded', '00')]
        namespace = {'Path': lambda path: SimpleNamespace(read_bytes=lambda: pickle.dumps(data)),
                     'pickle': pickle, 'VOL_DIR': '/synthetic', 'random': random,
                     'training_set': lambda game: data,
                     'train_model': lambda *args, **kwargs: (random.random(), torch.rand(8))}
        exec(compile(module, '<actual training setup before mocked trainer>', 'exec'), namespace)
        state = random.getstate()
        try:
            with torch.random.fork_rng(devices=[]), contextlib.redirect_stdout(io.StringIO()):
                torch.manual_seed(initial_seed)
                random.seed(initial_seed)
                return namespace[entry](['synthetic'], [], 'synthetic')
        finally:
            random.setstate(state)

    def test_remote_and_local_setup_reset_torch_and_python_randomness(self):
        for entry in ('remote_run', 'run_local'):
            with self.subTest(entry=entry):
                first = self.training_entry_randomness(entry, 11)
                second = self.training_entry_randomness(entry, 97)
                self.assertEqual(first[0], second[0])
                torch.testing.assert_close(first[1], second[1], rtol=0, atol=0)

    def test_local_and_remote_enter_trainer_with_same_seed(self):
        local = self.training_entry_randomness('run_local', 17)
        remote = self.training_entry_randomness('remote_run', 31)
        self.assertEqual(local[0], remote[0])
        torch.testing.assert_close(local[1], remote[1], rtol=0, atol=0)

    def loss(self, numbers):
        source = ast.parse(inspect.getsource(jersey_model.train_model))
        assignment = next(node for node in ast.walk(source) if isinstance(node, ast.Assign)
                          and any(isinstance(target, ast.Name) and target.id == "loss" for target in node.targets))
        logits = [torch.zeros((len(numbers), count), requires_grad=True) for count in (2, 10, 10)]
        targets = torch.tensor([jersey_model.encode(number) for number in numbers])
        expression = compile(ast.Expression(assignment.value), "<actual jersey training loss>", "eval")
        value = eval(expression, {"F": F, "a": logits[0], "b": logits[1], "c": logits[2], "y": targets})
        return value, logits, targets

    def test_single_digit_batch_has_finite_loss_without_second_digit_labels(self):
        loss, logits, targets = self.loss(["3", "8"])
        self.assertTrue(torch.isfinite(loss).item())
        expected = F.cross_entropy(logits[0], targets[:, 0]) + F.cross_entropy(logits[1], targets[:, 1])
        torch.testing.assert_close(loss, expected)
        loss.backward()
        torch.testing.assert_close(logits[2].grad, torch.zeros_like(logits[2]))

    def test_mixed_and_two_digit_losses_keep_existing_mean_weighting(self):
        for numbers in (["3", "12", "8"], ["12", "23"]):
            with self.subTest(numbers=numbers):
                loss, logits, targets = self.loss(numbers)
                expected = sum(F.cross_entropy(logit, targets[:, index], ignore_index=-100)
                               for index, logit in enumerate(logits))
                torch.testing.assert_close(loss, expected)
                loss.backward()
                self.assertTrue(all(torch.isfinite(logit.grad).all().item() for logit in logits))

    def test_partial_single_example_batch_has_finite_loss(self):
        for number in ("0", "7", "12"):
            with self.subTest(number=number):
                loss, _, _ = self.loss([number])
                self.assertTrue(torch.isfinite(loss).item())

    def test_invalid_setup_is_rejected_before_model_construction(self):
        for overrides in ({"data": []}, {"epochs": 0}, {"epochs": -1}, {"epochs": True},
                          {"batch": 0}, {"batch": True}, {"workers": -1}, {"workers": True}):
            with self.subTest(overrides=overrides):
                arguments = {"data": [(b"synthetic", "7")], "device": "cpu", "epochs": 1, "batch": 2, "workers": 0}
                arguments.update(overrides)
                with patch.object(jersey_model, "build_model", side_effect=AssertionError("Model construction forbidden")) as model:
                    with self.assertRaises(ValueError):
                        jersey_model.train_model(**arguments)
                    model.assert_not_called()

    def test_small_dataset_keeps_partial_batch_before_model_construction(self):
        class StopBeforeModel(Exception):
            pass

        with patch("torch.utils.data.DataLoader", wraps=torch.utils.data.DataLoader) as loader, \
                patch.object(jersey_model, "build_model", side_effect=StopBeforeModel):
            with self.assertRaises(StopBeforeModel):
                jersey_model.train_model([(b"synthetic", "7")], device="cpu", epochs=1, batch=128, workers=0)
        self.assertFalse(loader.call_args.kwargs["drop_last"])

    def test_encoder_rejects_labels_outside_prediction_vocabulary(self):
        for number in (None, True, 7, "", "123", "01", "-1", " 7", "７"):
            with self.subTest(number=number):
                with self.assertRaisesRegex(ValueError, "label"):
                    jersey_model.encode(number)

    def test_supported_labels_have_distinct_encoding_and_valid_heads(self):
        numbers = {str(number) for number in range(100)} | {"00"}
        encoded = {jersey_model.encode(number) for number in numbers}
        self.assertEqual(len(encoded), 101)
        for length, first, second in encoded:
            self.assertIn(length, (0, 1))
            self.assertIn(first, range(10))
            self.assertIn(second, range(10) if length else (-100,))

    def test_invalid_labels_fail_before_loader_or_model_construction(self):
        for number in (None, True, 7, "", "123", "01", "-1", " 7", "７"):
            with self.subTest(number=number), patch("torch.utils.data.DataLoader") as loader, \
                    patch.object(jersey_model, "build_model", side_effect=AssertionError("Model forbidden")) as model:
                with self.assertRaisesRegex(ValueError, "label"):
                    jersey_model.train_model([(b"synthetic", number)], device="cpu", workers=0)
                loader.assert_not_called()
                model.assert_not_called()

    def test_invalid_crop_rows_fail_before_loader_or_model_construction(self):
        for row in (None, [b"synthetic"], [b"synthetic", "7", "extra"], "invalid",
                    (None, "7"), (b"", "7"), ("synthetic", "7")):
            with self.subTest(row=row), patch("torch.utils.data.DataLoader") as loader, \
                    patch.object(jersey_model, "build_model", side_effect=AssertionError("Model forbidden")) as model:
                with self.assertRaisesRegex(ValueError, "crop"):
                    jersey_model.train_model([row], device="cpu", workers=0)
                loader.assert_not_called()
                model.assert_not_called()


if __name__ == "__main__":
    unittest.main()
