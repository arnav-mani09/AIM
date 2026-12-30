"""Production-independent synthetic sampling diagnostics; no footage or inference."""

import copy
import unittest

from ml.tools import make_sampling_eval as evaluation


class MakeSamplingExperimentTest(unittest.TestCase):
    def test_missing_samples_reproduce_production_sensitivity(self):
        dense = evaluation.shots.decide(evaluation.attempt(evaluation.DENSE_DROP))
        sparse = evaluation.shots.decide(evaluation.attempt(evaluation.SPARSE_DROP))
        self.assertTrue(dense['made'])
        self.assertFalse(sparse['made'])

    def test_candidate_recovers_the_sparse_synthetic_positive(self):
        result, samples = evaluation.crossing_probe(evaluation.attempt(evaluation.SPARSE_DROP), 0.35)
        self.assertTrue(result['made'])
        self.assertEqual(len(samples), 1)
        self.assertEqual(samples[0]['source'], 'hypothetical_linear_crossing')
        self.assertGreater(samples[0]['time'], 0.2)
        self.assertLess(samples[0]['time'], 0.5)

    def test_unchanged_negative_controls_remain_misses(self):
        for case in evaluation.fixtures():
            if case['expected_make'] or case['name'] in {
                'upward_bounce', 'sideways_escape', 'long_gap',
                'ball_switch_indistinguishable_from_make',
            }:
                continue
            with self.subTest(case=case['name']):
                result, _ = evaluation.crossing_probe(case['shot'], 0.35)
                self.assertFalse(result['made'])

    def test_unobservable_ball_switch_blocks_promotion(self):
        report = evaluation.run_experiment(0.35)
        cases = {case['name']: case for case in report['cases']}
        indistinguishable = cases['ball_switch_indistinguishable_from_make']
        self.assertFalse(indistinguishable['expected_make'])
        self.assertTrue(indistinguishable['candidate_make'])
        self.assertFalse(report['promotion_ready'])
        self.assertFalse(report['production_change'])
        self.assertEqual(report['baseline_errors'], 2)
        self.assertEqual(report['candidate_errors'], 4)

    def test_hypothetical_exit_shifts_veto_windows_and_creates_errors(self):
        cases = {case['name']: case for case in evaluation.run_experiment(0.35)['cases']}
        for name in ('upward_bounce', 'sideways_escape'):
            with self.subTest(name=name):
                self.assertFalse(cases[name]['baseline_make'])
                self.assertTrue(cases[name]['candidate_make'])
                self.assertFalse(cases[name]['expected_make'])

    def test_legacy_long_disappearance_is_not_a_new_candidate_error(self):
        cases = {case['name']: case for case in evaluation.run_experiment(0.35)['cases']}
        self.assertTrue(cases['long_gap']['baseline_make'])
        self.assertTrue(cases['long_gap']['candidate_make'])
        self.assertEqual(cases['long_gap']['hypothetical_samples'], [])

    def test_input_path_remains_unchanged(self):
        shot = evaluation.attempt(evaluation.SPARSE_DROP)
        original = copy.deepcopy(shot)
        evaluation.crossing_probe(shot, 0.35)
        self.assertEqual(shot, original)

    def test_shorter_gap_does_not_fill_longer_occlusion(self):
        result, samples = evaluation.crossing_probe(evaluation.attempt(evaluation.SPARSE_DROP), 0.2)
        self.assertFalse(result['made'])
        self.assertEqual(samples, [])

    def test_invalid_gaps_are_rejected(self):
        for value in (0, -1, float('nan'), float('inf'), True, '0.35', None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                evaluation.crossing_probe(evaluation.attempt(evaluation.SPARSE_DROP), value)

    def test_changed_rim_does_not_invent_a_crossing(self):
        case = next(case for case in evaluation.fixtures() if case['name'] == 'changed_rim_geometry')
        _, samples = evaluation.crossing_probe(case['shot'], 0.35)
        self.assertEqual(samples, [])


if __name__ == '__main__':
    unittest.main()
