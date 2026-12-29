import unittest

from ml.tools.three_point import release_holder


class ReleaseContinuityTest(unittest.TestCase):
    def holder(self, times):
        player = [1, 80, 100, 120, 200, .9, 7]
        document = {"fps": 10, "frames": [[index / 10, [player]] for index in range(12)]}
        return release_holder(document, [(time, 100, 120) for time in times], {}, None)

    def test_missing_observations_do_not_establish_release(self):
        self.assertIsNone(self.holder([1.0, .6]))

    def test_adjacent_observations_preserve_release(self):
        self.assertEqual(self.holder([1.0, .9]), (7, 1.0))

    def test_duplicate_frame_does_not_establish_release(self):
        self.assertIsNone(self.holder([1.0, 1.001]))

    def test_continuity_can_restart_after_gap(self):
        self.assertEqual(self.holder([1.0, .6, .5]), (7, .6))

    def test_forward_path_does_not_establish_backward_release(self):
        self.assertIsNone(self.holder([.9, 1.0]))
