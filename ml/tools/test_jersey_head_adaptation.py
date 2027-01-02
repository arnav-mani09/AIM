"""Synthetic CPU optimization only: no pretrained models, data files or network."""

import copy
import unittest
from types import SimpleNamespace

import torch
import torch.nn as nn

from ml.tools.jersey_head_adaptation import fit_heads


class JerseyHeadAdaptationTest(unittest.TestCase):
    def setUp(self):
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(31)
            self.model = nn.Module()
            self.model.body = nn.Sequential(nn.Linear(4, 4), nn.BatchNorm1d(4))
            self.model.length = nn.Linear(4, 2)
            self.model.first = nn.Linear(4, 10)
            self.model.second = nn.Linear(4, 10)
        self.features = torch.eye(4)
        self.numbers = ['5', '10', '23', '00']

    def fit(self, **kwargs):
        return fit_heads(self.model, self.features, self.numbers, **kwargs)

    def test_actual_optimization_reduces_loss(self):
        heads, losses = self.fit()
        self.assertEqual(len(losses), 40)
        self.assertLess(losses[-1], losses[0])
        self.assertFalse(heads.training)

    def test_baseline_body_heads_buffers_and_features_unchanged(self):
        original = copy.deepcopy(self.model.state_dict())
        features = self.features.clone()
        self.fit(steps=2)
        for name, value in self.model.state_dict().items():
            torch.testing.assert_close(value, original[name], rtol=0, atol=0)
        torch.testing.assert_close(features, self.features, rtol=0, atol=0)
        self.assertTrue(self.model.training)

    def test_repeated_fits_start_from_original_not_previous_fold(self):
        first, first_losses = self.fit(steps=3)
        second, second_losses = self.fit(steps=3)
        self.assertEqual(first_losses, second_losses)
        for name, value in first.state_dict().items():
            torch.testing.assert_close(value, second.state_dict()[name], rtol=0, atol=0)

    def test_caller_cpu_rng_state_preserved(self):
        before = torch.get_rng_state().clone()
        self.fit(steps=2)
        self.assertTrue(torch.equal(before, torch.get_rng_state()))

    def test_single_digit_batches_have_finite_loss_and_zero_second_gradient(self):
        heads, losses = fit_heads(self.model, self.features, ['0', '5', '1', '2'], steps=2)
        self.assertTrue(all(torch.isfinite(torch.tensor(losses))))
        for parameter in heads['second'].parameters():
            self.assertTrue(torch.equal(parameter.grad, torch.zeros_like(parameter.grad)))

    def test_single_and_double_zero_keep_different_targets(self):
        _, single = fit_heads(self.model, self.features[:1], ['0'], steps=1)
        _, double = fit_heads(self.model, self.features[:1], ['00'], steps=1)
        self.assertNotEqual(single, double)

    def test_input_autograd_graph_is_not_used(self):
        self.features.requires_grad_(True)
        self.fit(steps=1)
        self.assertIsNone(self.features.grad)

    def test_frozen_input_heads_can_be_adapted_without_unfreezing_original(self):
        self.model.requires_grad_(False)
        heads, _ = self.fit(steps=1)
        self.assertTrue(all(parameter.requires_grad for parameter in heads.parameters()))
        self.assertTrue(all(not parameter.requires_grad for parameter in self.model.parameters()))

    def test_invalid_features_rejected(self):
        for features in [None, torch.empty((0, 4)), torch.empty((2, 0)), torch.zeros(4),
                         torch.zeros((4, 4), dtype=torch.float64), torch.full((4, 4), float('nan'))]:
            with self.subTest(features=features), self.assertRaises(ValueError):
                fit_heads(self.model, features, self.numbers)

    def test_invalid_numbers_rejected(self):
        for numbers in [None, [], ['5'] * 3, ['5', '10', '23', '01'], ['5', '10', '23', None]]:
            with self.subTest(numbers=numbers), self.assertRaises(ValueError):
                fit_heads(self.model, self.features, numbers)

    def test_invalid_training_parameters_rejected(self):
        for options in [{'steps': 0}, {'steps': True}, {'steps': 1.5}, {'learning_rate': 0},
                        {'learning_rate': True}, {'learning_rate': float('inf')},
                        {'seed': True}, {'seed': -1}, {'seed': 2 ** 63}]:
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.fit(**options)

    def test_incompatible_or_nonfinite_heads_rejected(self):
        for model in [SimpleNamespace(), SimpleNamespace(length=nn.Linear(3, 2)),
                      SimpleNamespace(length=nn.Linear(4, 3))]:
            with self.subTest(model=model), self.assertRaises(ValueError):
                fit_heads(model, self.features, self.numbers)
        with torch.no_grad():
            self.model.first.weight.fill_(float('nan'))
        with self.assertRaises(ValueError):
            self.fit()


if __name__ == '__main__':
    unittest.main()
