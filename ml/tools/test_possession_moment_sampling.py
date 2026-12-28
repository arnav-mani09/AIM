"""Synthetic evaluation sampling controls without tracks, film or labels."""

import math
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import possession_eval as evaluation


class MomentSamplingTest(unittest.TestCase):
    def setUp(self):
        self.result = {"doc": {}, "window": [0.0, 60.0], "half_break": None,
                       "split": {"shots": []}}
        self.players = patch.object(evaluation.P, "players_around", return_value=20)
        self.moving = patch.object(evaluation, "motion", return_value=1.0)
        self.players.start()
        self.moving.start()
        self.addCleanup(self.players.stop)
        self.addCleanup(self.moving.stop)

    def sample(self, values, count):
        generator = Mock()
        generator.uniform.side_effect = values
        with patch.object(evaluation.random, "Random", return_value=generator):
            return evaluation.sample_moments(self.result, n=count)

    def test_repeated_quantized_times_do_not_count_as_new_moments(self):
        self.assertEqual(self.sample([10.01, 10.02, 20.0], 2), [10.0, 20.0])

    def test_no_eligible_moments_fails_with_bounded_diagnostics(self):
        with patch.object(evaluation.P, "players_around", return_value=0) as players, \
                self.assertRaisesRegex(ValueError, "0.*2.*attempt"):
            def limited(*args):
                if players.call_count > 1000:
                    self.fail("Sampler exceeded its bounded attempt budget")
                return 0
            players.side_effect = limited
            evaluation.sample_moments(self.result, n=2)

    def test_insufficient_unique_moments_fail_instead_of_returning_duplicates(self):
        with patch.object(evaluation.random.Random, "uniform", return_value=10.0), \
                self.assertRaisesRegex(ValueError, "1.*2.*attempt"):
            evaluation.sample_moments(self.result, n=2)

    def test_invalid_motion_cannot_become_a_labeling_candidate(self):
        for invalid in (None, math.nan, math.inf, -math.inf):
            with self.subTest(motion=invalid), \
                    patch.object(evaluation, "motion", side_effect=[invalid, 1.0]):
                self.assertEqual(self.sample([10.0, 20.0], 1), [20.0])

    def test_draws_rounding_outside_original_window_are_rejected(self):
        self.result["window"] = [1.004, 2.096]
        self.assertEqual(self.sample([1.004, 2.096, 1.5], 1), [1.5])

    def test_existing_shot_and_halftime_exclusions_remain(self):
        self.result["half_break"] = [20.0, 30.0]
        self.result["split"]["shots"] = [{"t": 10.0}]
        self.assertEqual(self.sample([10.0, 9.5, 12.0, 15.0, 35.0, 40.0], 1), [40.0])

    def test_seeded_qualifying_draws_remain_deterministic_and_sorted(self):
        first = evaluation.sample_moments(self.result, n=10, seed=7)
        second = evaluation.sample_moments(self.result, n=10, seed=7)
        self.assertEqual(first, second)
        self.assertEqual(first, sorted(first))
        self.assertEqual(len(set(first)), 10)

    def test_invalid_count_and_window_fail_before_sampling(self):
        for count in (-1, 1.5, True):
            with self.subTest(count=count), self.assertRaises(ValueError):
                evaluation.sample_moments(self.result, n=count)
        for window in ((2.0, 1.0), (math.nan, 2.0), (0.0, math.inf)):
            with self.subTest(window=window), self.assertRaises(ValueError):
                evaluation.sample_moments({**self.result, "window": window}, n=0)

    def test_zero_request_does_not_draw(self):
        with patch.object(evaluation.random, "Random") as generator:
            self.assertEqual(evaluation.sample_moments(self.result, n=0), [])
        generator.assert_not_called()


if __name__ == "__main__":
    unittest.main()
