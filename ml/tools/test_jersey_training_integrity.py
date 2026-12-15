"""CPU loss arithmetic and loader setup only; no model construction or training."""

import ast
import inspect
import unittest
from unittest.mock import patch

import torch
import torch.nn.functional as F

try:
    from . import jersey_model
except ImportError:
    import jersey_model


class JerseyTrainingIntegrityTest(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
