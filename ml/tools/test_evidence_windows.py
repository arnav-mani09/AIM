import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import possession
import shot_split


def player(track=1, left=0):
    return [1, left, 0, left + 20, 100, 0.9, track]


def contact():
    return [[0, 8, 38, 12, 42, 0.9, 0], [2, 0, 0, 20, 100, 0.9, 2]]


def document(fps=10, duration=4):
    return {"fps": fps, "frame_size": [1000, 1000],
            "frames": [[index / fps, []] for index in range(int(duration * fps) + 1)]}


class EvidenceWindowsTest(unittest.TestCase):
    def test_pan_excludes_preceding_observation(self):
        for fps in (10, 50):
            with self.subTest(fps=fps):
                doc = document(fps)
                doc["frames"][1][1] = [player(track, 0) for track in range(3)]
                doc["frames"][2][1] = [player(track, 100) for track in range(3)]
                self.assertEqual(possession.pan_speed(doc, 1.5 / fps, 2 / fps), 0)

    def test_pan_includes_upper_boundary(self):
        doc = document(50)
        doc["frames"][28][1] = [player(track, 0) for track in range(3)]
        doc["frames"][29][1] = [player(track, 100) for track in range(3)]
        self.assertEqual(possession.pan_speed(doc, 0.56, 0.58), 5)

    def test_players_around_starts_at_first_in_window_observation(self):
        for fps in (10, 50):
            with self.subTest(fps=fps):
                doc = document(fps)
                doc["frames"][1][1] = [player()]
                doc["frames"][2][1] = [player(), player(2)]
                self.assertEqual(possession.players_around(doc, 1.5 / fps, 2 / fps), 2)

    def test_rebound_ref_includes_upper_boundary(self):
        doc = document(50)
        for index in range(5, 30):
            doc["frames"][index][1] = contact()
        self.assertTrue(possession.rebound_ref_handled(doc, 0.1, 0.58))
        self.assertFalse(possession.rebound_ref_handled(doc, 0.11, 0.58))

    def test_balls_excludes_earlier_observation(self):
        for fps in (10, 50):
            with self.subTest(fps=fps):
                doc = document(fps)
                doc["frames"][1][1] = contact()[:1]
                self.assertEqual(shot_split.balls_per_frame(doc, 2 / fps, 0.5 / fps), 0)

    def test_balls_includes_upper_observation(self):
        for fps in (10, 50):
            with self.subTest(fps=fps):
                doc = document(fps)
                doc["frames"][2][1] = contact()[:1]
                self.assertEqual(shot_split.balls_per_frame(doc, 2 / fps, 0.5 / fps), 1)
                self.assertEqual(shot_split.balls_per_frame(doc, 2 / fps, 0), 1)

    def test_balls_wholly_negative_window_is_empty(self):
        doc = document()
        doc["frames"][0][1] = contact()[:1]
        self.assertEqual(shot_split.balls_per_frame(doc, -2, 0.1), 0)

    def test_players_on_screen_excludes_rounded_earlier_observation(self):
        for fps in (10, 50):
            with self.subTest(fps=fps):
                doc = document(fps)
                doc["frames"][8][1] = [player()]
                self.assertEqual(shot_split.players_on_screen(doc, 10.4 / fps, 2 / fps), 0)

    def test_players_on_screen_includes_upper_boundary(self):
        doc = document()
        doc["frames"][10][1] = [player()]
        self.assertEqual(shot_split.players_on_screen(doc, 1, 0), 1)

    def test_shooter_excludes_future_rounded_observation(self):
        for fps in (10, 50):
            with self.subTest(fps=fps):
                doc = document(fps)
                doc["frames"][21][1] = [player(7)] + contact()[:1]
                self.assertIsNone(shot_split.shooter(doc, 20.6 / fps))

    def test_shooter_includes_exact_lower_boundary(self):
        doc = document(50)
        time = 2.58
        lower = time - shot_split.SHOOTER_LOOKBACK
        doc["frames"] = [[lower, [player(7)] + contact()[:1]], [time, []]]
        self.assertEqual(shot_split.shooter(doc, time), 7)

    def test_motion_does_not_read_past_window(self):
        for fps in (10, 50):
            with self.subTest(fps=fps):
                doc = document(fps)
                for index in (1, 1 + fps // 2):
                    doc["frames"][index][1] = [player(track, track * index * 10) for track in range(3)]
                self.assertIsNone(shot_split.motion(doc, 1 / fps, 1 / fps + 0.4))

    def test_motion_rejects_rounded_observations_outside_either_boundary(self):
        for fps in (10, 50):
            for numerator, first in ((1.4, 1), (1.6, 2)):
                with self.subTest(fps=fps, numerator=numerator):
                    doc = document(fps)
                    for index in (first, first + fps // 2):
                        doc["frames"][index][1] = [player(track, track * index * 10) for track in range(3)]
                    start = numerator / fps
                    self.assertIsNone(shot_split.motion(doc, start, start + 0.5))

    def test_pan_production_subtraction_excludes_earlier_observation(self):
        doc = document()
        doc["frames"][2][1] = [player(track, 0) for track in range(3)]
        doc["frames"][3][1] = [player(track, 100) for track in range(3)]
        self.assertEqual(possession.pan_speed(doc, 4.3 - 4, 4.3 + 1), 0)

    def test_rebound_contact_requirement_is_unchanged(self):
        for fps in (10, 50):
            with self.subTest(fps=fps):
                doc = document(fps)
                for index in range(fps // 2):
                    doc["frames"][index][1] = contact()
                self.assertTrue(possession.rebound_ref_handled(doc, 0, 0.5))
                self.assertFalse(possession.rebound_ref_handled(doc, 1 / fps, 0.5))

    def test_players_around_preserves_five_observation_stride(self):
        doc = document()
        for index, frame in enumerate(doc["frames"]):
            frame[1] = [player(track) for track in range(index % 4)]
        self.assertEqual(possession.players_around(doc, 1, 2), 2)

    def test_actual_ordered_timestamps_not_nominal_indices(self):
        doc = document()
        doc["frames"] = [[10.0, [player(7)] + contact()[:1]], [10.1, contact()]]
        self.assertEqual(possession.players_around(doc, 10, 10), 1)
        self.assertEqual(shot_split.balls_per_frame(doc, 10, 0), 1)
        self.assertEqual(shot_split.players_on_screen(doc, 10, 0), 1)
        self.assertEqual(shot_split.shooter(doc, 10), 7)

    def test_aligned_default_ten_fps_controls(self):
        doc = document()
        for index, frame in enumerate(doc["frames"]):
            frame[1] = [player(track, index * 2 + track * index) for track in range(3)] + contact()[:1]
        self.assertAlmostEqual(possession.pan_speed(doc, 1, 2), 0.03)
        self.assertEqual(possession.players_around(doc, 1, 2), 3)
        self.assertEqual(shot_split.balls_per_frame(doc, 1, 0.5), 1)
        self.assertEqual(shot_split.players_on_screen(doc, 1, 0.5), 3)
        self.assertEqual(shot_split.shooter(doc, 1), 0)
        self.assertAlmostEqual(shot_split.motion(doc, 1, 2), 0.1)

    def test_empty_reversed_and_outside_windows(self):
        for frames in ([], document()["frames"]):
            doc = {"fps": 10, "frame_size": [1000, 1000], "frames": frames}
            for start, end in ((2, 1), (10, 11), (-3, -2)):
                with self.subTest(frames=len(frames), start=start, end=end):
                    self.assertEqual(possession.pan_speed(doc, start, end), 0)
                    self.assertEqual(possession.players_around(doc, start, end), 0)
                    self.assertFalse(possession.rebound_ref_handled(doc, start, end))
                    self.assertIsNone(shot_split.motion(doc, start, end))


if __name__ == "__main__":
    unittest.main()
