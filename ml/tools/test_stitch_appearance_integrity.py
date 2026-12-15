"""In-memory raster, crop, and capture ownership regressions."""

from contextlib import ExitStack
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

try:
    from . import stitch_tracks
except ImportError:
    import stitch_tracks


class StitchAppearanceIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        directory = self.stack.enter_context(tempfile.TemporaryDirectory(prefix="aim-stitch-appearance-"))
        self.cache = Path(directory) / "synthetic.npz"
        self.frame = np.arange(20 * 20 * 3, dtype=np.uint8).reshape(20, 20, 3)
        self.capture = Mock()
        self.capture.get.return_value = 10.0
        self.capture.grab.return_value = True
        self.capture.retrieve.side_effect = lambda: (True, self.frame.copy())
        self.open_capture = self.stack.enter_context(patch.object(cv2, "VideoCapture", return_value=self.capture))
        self.doc = {"frame_size": [20, 20]}

    def extract(self, box=(4, 2, 16, 18)):
        probe = (0.0, 10, 18, 16, 1, 0, box)
        ends = {7: {"probe_start": probe, "probe_end": probe}}
        stitch_tracks.appearance(Path("never-open.mp4"), self.doc, ends, self.cache)
        return ends[7]

    def test_valid_native_crop_preserves_trimmed_histogram_input(self):
        with patch.object(cv2, "calcHist", wraps=cv2.calcHist) as histogram:
            result = self.extract()
        expected = cv2.cvtColor(self.frame, cv2.COLOR_BGR2HSV)[2:10, 6:14]
        np.testing.assert_array_equal(histogram.call_args_list[0].args[0][0], expected)
        self.assertEqual(set(result) - {"probe_start", "probe_end"}, {"hist_start", "hist_end"})

    def test_source_raster_is_normalized_to_declared_detection_coordinates(self):
        self.frame = np.arange(40 * 40 * 3, dtype=np.uint8).reshape(40, 40, 3)
        expected = cv2.cvtColor(cv2.resize(self.frame, (20, 20)), cv2.COLOR_BGR2HSV)[2:10, 6:14]
        with patch.object(cv2, "calcHist", wraps=cv2.calcHist) as histogram:
            self.extract()
        np.testing.assert_array_equal(histogram.call_args_list[0].args[0][0], expected)

    def test_negative_upper_bounds_do_not_sample_unrelated_pixels(self):
        for box in ((-20, 2, -4, 18), (4, -20, 16, -4)):
            with self.subTest(box=box):
                self.cache.unlink(missing_ok=True)
                result = self.extract(box)
                self.assertNotIn("hist_start", result)
                self.assertNotIn("hist_end", result)

    def test_capture_released_after_success(self):
        self.extract()
        self.capture.release.assert_called_once()

    def test_capture_released_after_decode_failure(self):
        self.capture.retrieve.side_effect = RuntimeError("synthetic decode failure")
        with self.assertRaisesRegex(RuntimeError, "synthetic decode"):
            self.extract()
        self.capture.release.assert_called_once()
        self.assertFalse(self.cache.exists())

    def test_capture_released_after_transform_failure(self):
        with patch.object(cv2, "cvtColor", side_effect=RuntimeError("synthetic transform failure")):
            with self.assertRaisesRegex(RuntimeError, "synthetic transform"):
                self.extract()
        self.capture.release.assert_called_once()

    def test_invalid_dimensions_are_rejected_before_capture(self):
        for frame_size in (None, [], [20], [0, 20], [20, -1], [True, 20], [20.0, 20]):
            with self.subTest(frame_size=frame_size):
                self.doc["frame_size"] = frame_size
                with self.assertRaisesRegex(ValueError, "frame_size"):
                    self.extract()
                self.open_capture.assert_not_called()

    def test_invalid_video_rate_cannot_publish_appearance(self):
        for fps in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(fps=fps):
                self.capture.reset_mock()
                self.capture.get.return_value = fps
                with self.assertRaisesRegex(ValueError, "frame rate"):
                    self.extract()
                self.capture.release.assert_called_once()
                self.assertFalse(self.cache.exists())

    def test_empty_selection_does_not_open_video(self):
        stitch_tracks.appearance(Path("never-open.mp4"), self.doc, {}, self.cache)
        self.open_capture.assert_not_called()

    def test_loaded_cache_is_closed_without_opening_video(self):
        np.savez_compressed(self.cache, **{"7_start": np.ones(256, dtype=np.float32)})
        saved = np.load(self.cache)
        self.addCleanup(saved.close)
        with patch.object(np, "load", return_value=saved):
            result = self.extract()
        self.assertIsNone(saved.zip)
        np.testing.assert_array_equal(result["hist_start"], np.ones(256, dtype=np.float32))
        self.open_capture.assert_not_called()


if __name__ == "__main__":
    unittest.main()
