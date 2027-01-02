"""Synthetic controls for post-shot track-switch contamination."""

import copy
import unittest

from ml.tools.temporal_track_colors import temporal_color_group


class TemporalTrackColorsTest(unittest.TestCase):
    def setUp(self):
        self.centers = [[200, 128, 128], [40, 128, 128]]
        self.before = [(index / 10, self.centers[0][:]) for index in range(6)]
        self.after = [(1 + index / 10, self.centers[1][:]) for index in range(12)]

    def group(self, samples, **kwargs):
        return temporal_color_group(samples, self.centers, as_of=0.5, **kwargs)

    def test_future_identity_switch_cannot_relabel_earlier_shooter(self):
        from worker.vision import color_groups
        whole_track = color_groups({13: [color for _, color in self.before + self.after],
                                    14: [self.centers[0]] * 6})
        self.assertNotEqual(whole_track['track_group']['13'], whole_track['track_group']['14'])
        self.assertEqual(self.group(self.before + self.after)['group'], 0)

    def test_appending_future_samples_does_not_change_result(self):
        self.assertEqual(self.group(self.before), self.group(self.before + self.after))

    def test_new_holder_can_have_different_later_color(self):
        result = temporal_color_group(self.before + self.after, self.centers,
                                      as_of=2.1, lookback=0.6)
        self.assertEqual(result['group'], 1)

    def test_inclusive_boundaries_and_exclusion(self):
        result = temporal_color_group([(0, self.centers[1]), (1, self.centers[0]),
                                      (2, self.centers[0]), (2.01, self.centers[1])],
                                     self.centers, as_of=2, lookback=1, min_samples=2)
        self.assertEqual((result['samples'], result['first_time'], result['last_time']), (2, 1, 2))
        self.assertEqual(result['group'], 0)

    def test_insufficient_evidence_abstains(self):
        for samples in [[], self.before[:4]]:
            with self.subTest(samples=samples):
                self.assertEqual(self.group(samples)['group'], 'unsure')

    def test_stable_tracks_preserve_either_color_group(self):
        for group in (0, 1):
            samples = [(index / 10, self.centers[group]) for index in range(6)]
            with self.subTest(group=group):
                self.assertEqual(self.group(samples)['group'], group)

    def test_conflicting_colors_inside_window_can_still_be_ambiguous(self):
        samples = [(index / 10, self.centers[index % 2]) for index in range(6)]
        self.assertEqual(self.group(samples)['group'], 'unsure')

    def test_midpoint_and_identical_centers_abstain(self):
        midpoint = [(index / 10, [120, 128, 128]) for index in range(6)]
        self.assertEqual(self.group(midpoint)['group'], 'unsure')
        self.assertEqual(temporal_color_group(self.before, [self.centers[0]] * 2,
                                             as_of=0.5)['group'], 'unsure')

    def test_order_independent_without_mutating_inputs(self):
        original = copy.deepcopy((self.before, self.centers))
        self.assertEqual(self.group(self.before), self.group(list(reversed(self.before))))
        self.assertEqual((self.before, self.centers), original)

    def test_duplicate_observations_cannot_inflate_support(self):
        with self.assertRaisesRegex(ValueError, 'unique'):
            self.group([self.before[0]] * 5)

    def test_invalid_times_rejected(self):
        for value in [True, None, -1, float('nan'), float('inf')]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                temporal_color_group(self.before, self.centers, as_of=value)
            with self.subTest(sample=value), self.assertRaises(ValueError):
                self.group([(value, self.centers[0])])

    def test_invalid_parameters_rejected(self):
        for lookback in [0, -1, True, float('inf')]:
            with self.subTest(lookback=lookback), self.assertRaises(ValueError):
                self.group(self.before, lookback=lookback)
        for count in [0, -1, 2.5, True]:
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.group(self.before, min_samples=count)

    def test_malformed_colors_and_centers_rejected(self):
        for color in [None, [128], [128, 128, True], [256, 128, 128],
                      [-1, 128, 128], [float('nan'), 128, 128]]:
            with self.subTest(color=color), self.assertRaises(ValueError):
                self.group([(0, color)])
            with self.subTest(center=color), self.assertRaises(ValueError):
                temporal_color_group(self.before, [color, self.centers[1]], as_of=0.5)
        for centers in [None, [], self.centers[:1]]:
            with self.subTest(centers=centers), self.assertRaises(ValueError):
                temporal_color_group(self.before, centers, as_of=0.5)

    def test_malformed_samples_rejected_even_outside_window(self):
        for sample in [None, [0], [0, self.centers[0], 4], [99, None]]:
            with self.subTest(sample=sample), self.assertRaises(ValueError):
                self.group([sample])


if __name__ == '__main__':
    unittest.main()
