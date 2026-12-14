"""Clock contracts and remote image wiring without capture or inference."""

import ast
from pathlib import Path
import unittest
from unittest.mock import Mock

import cv2

try:
    from . import video_clock
except ImportError:
    import video_clock


class VideoClockTest(unittest.TestCase):
    def test_valid_integer_and_fractional_rate_clocks_match(self):
        for fps in (10, 24, 25, 30, 30000 / 1001, 60000 / 1001):
            for index in (0, 1, 10, 1200):
                with self.subTest(fps=fps, index=index):
                    self.assertTrue(video_clock.frame_clock_matches(index / fps * 1000, index, fps))

    def test_missing_nonfinite_boolean_and_nonpositive_rates_are_rejected(self):
        for fps in (None, True, False, 0, -1, float("nan"), float("inf"), "30"):
            with self.subTest(fps=fps):
                self.assertFalse(video_clock.frame_clock_matches(0, 0, fps))

    def test_invalid_timestamps_and_frame_indices_are_rejected(self):
        for value in (None, True, -1, float("nan"), float("inf"), "10"):
            with self.subTest(value=value):
                self.assertFalse(video_clock.frame_clock_matches(value, 0, 10))
                self.assertFalse(video_clock.frame_clock_matches(0, value, 10))
        self.assertFalse(video_clock.frame_clock_matches(150, 1.5, 10))

    def test_reporting_roundoff_does_not_permit_a_different_frame(self):
        self.assertTrue(video_clock.frame_clock_matches(1000.5, 10, 10))
        self.assertFalse(video_clock.frame_clock_matches(1010, 10, 10))
        self.assertFalse(video_clock.frame_clock_matches(1100, 10, 10))

    def test_capture_uses_last_decoded_frame_not_next_frame(self):
        capture = Mock()
        capture.get.side_effect = {cv2.CAP_PROP_FPS: 10, cv2.CAP_PROP_POS_FRAMES: 11,
                                   cv2.CAP_PROP_POS_MSEC: 1000}.__getitem__
        self.assertTrue(video_clock.capture_clock_matches(capture))

    def test_requested_time_must_be_within_nearest_frame_and_reporting_allowance(self):
        capture = Mock()
        capture.get.side_effect = {cv2.CAP_PROP_FPS: 10, cv2.CAP_PROP_POS_FRAMES: 2,
                                   cv2.CAP_PROP_POS_MSEC: 100}.__getitem__
        for requested in (0.05, 0.1, 0.15, 0.1505):
            with self.subTest(requested=requested):
                self.assertTrue(video_clock.capture_clock_matches(capture, requested))
        for requested in (0.048, 0.152, 0.4):
            with self.subTest(requested=requested):
                self.assertFalse(video_clock.capture_clock_matches(capture, requested))

    def test_invalid_requested_times_are_rejected(self):
        capture = Mock()
        capture.get.side_effect = {cv2.CAP_PROP_FPS: 10, cv2.CAP_PROP_POS_FRAMES: 2,
                                   cv2.CAP_PROP_POS_MSEC: 100}.__getitem__
        for requested in (True, -1, float("nan"), float("inf"), "0.1"):
            with self.subTest(requested=requested):
                self.assertFalse(video_clock.capture_clock_matches(capture, requested))

    def test_unavailable_or_unread_capture_position_is_rejected(self):
        for next_frame in (None, True, 0, -1, float("nan"), float("inf"), 1.5):
            with self.subTest(next_frame=next_frame):
                capture = Mock()
                capture.get.side_effect = {cv2.CAP_PROP_FPS: 10, cv2.CAP_PROP_POS_FRAMES: next_frame,
                                           cv2.CAP_PROP_POS_MSEC: 0}.__getitem__
                self.assertFalse(video_clock.capture_clock_matches(capture))

    def test_events_worker_image_contains_shared_clock_module(self):
        worker = Path(__file__).resolve().parents[2] / "worker" / "film_worker.py"
        tree = ast.parse(worker.read_text())
        mappings = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add_local_file":
                strings = [child.value for argument in node.args for child in ast.walk(argument)
                           if isinstance(child, ast.Constant) and isinstance(child.value, str)]
                mappings.append(strings)
        self.assertIn(["video_clock.py", "/root/video_clock.py"], mappings)


if __name__ == "__main__":
    unittest.main()
