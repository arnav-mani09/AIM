"""In-memory raster, crop, and capture ownership regressions."""

from contextlib import ExitStack
from pathlib import Path
import shutil
import subprocess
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
        self.capture.get.side_effect = lambda field: (
            self.capture.get.return_value if field == cv2.CAP_PROP_FPS
            else self.capture.grab.call_count if field == cv2.CAP_PROP_POS_FRAMES
            else (self.capture.grab.call_count - 1) * 1000 / self.capture.get.return_value
        )
        self.capture.grab.return_value = True
        self.capture.retrieve.side_effect = lambda: (True, self.frame.copy())
        self.open_capture = self.stack.enter_context(patch.object(cv2, "VideoCapture", return_value=self.capture))
        self.doc = {"frame_size": [20, 20]}

    def extract(self, box=(4, 2, 16, 18)):
        self.capture.grab.reset_mock()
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

    def test_inconsistent_decoded_clock_cannot_publish_appearance(self):
        self.capture.get.side_effect = lambda field: {
            cv2.CAP_PROP_FPS: 10.0, cv2.CAP_PROP_POS_FRAMES: 1.0, cv2.CAP_PROP_POS_MSEC: 100.0,
        }[field]
        result = self.extract()
        self.assertNotIn("hist_start", result)
        self.assertNotIn("hist_end", result)

    def test_consistent_but_wrong_decoded_frame_cannot_publish_appearance(self):
        self.capture.get.side_effect = lambda field: {
            cv2.CAP_PROP_FPS: 10.0, cv2.CAP_PROP_POS_FRAMES: 2.0, cv2.CAP_PROP_POS_MSEC: 100.0,
        }[field]
        result = self.extract()
        self.assertNotIn("hist_start", result)
        self.assertNotIn("hist_end", result)

    def test_unavailable_decoded_clock_cannot_publish_appearance(self):
        self.capture.get.side_effect = lambda field: 10.0 if field == cv2.CAP_PROP_FPS else float("nan")
        result = self.extract()
        self.assertNotIn("hist_start", result)
        self.assertNotIn("hist_end", result)

    def test_valid_later_probe_keeps_native_frame_sampling(self):
        probe = (0.4, 10, 18, 16, 1, 4, (4, 2, 16, 18))
        ends = {7: {"probe_start": probe, "probe_end": probe}}
        stitch_tracks.appearance(Path("never-open.mp4"), self.doc, ends, self.cache)
        self.assertIn("hist_start", ends[7])
        self.assertIn("hist_end", ends[7])
        self.assertEqual(self.capture.grab.call_count, 5)
        self.capture.release.assert_called_once()


class StitchAppearanceDecodedClockTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg"), "Synthetic video tools unavailable")
    def test_actual_constant_rate_decode_preserves_probe_pixels(self):
        base = np.arange(32 * 32 * 3, dtype=np.uint16).reshape(32, 32, 3)
        frames = np.stack([((base + frame_index * 19) % 256).astype(np.uint8) for frame_index in range(10)])
        self.assertFalse(np.array_equal(frames[4], frames[8]))
        with tempfile.TemporaryDirectory(prefix="aim-stitch-cfr-") as directory:
            source = Path(directory) / "synthetic.mov"
            cache = Path(directory) / "synthetic.npz"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", "32x32", "-r", "10", "-i", "pipe:0", "-c:v", "png", str(source)],
                           input=frames.tobytes(), check=True, capture_output=True, timeout=15)
            ends = {7: {"probe_start": (0.4, 8, 14, 12, 1, 4, (2, 2, 14, 14)),
                        "probe_end": (0.8, 8, 14, 12, 1, 8, (2, 2, 14, 14))}}
            with patch.object(cv2, "calcHist", wraps=cv2.calcHist) as histogram:
                stitch_tracks.appearance(source, {"frame_size": [16, 16]}, ends, cache)
            self.assertEqual(histogram.call_count, 4)
            for call, frame_index, top, bottom in zip(histogram.call_args_list, (4, 4, 8, 8),
                                                      (2, 8, 2, 8), (8, 14, 8, 14)):
                expected = cv2.cvtColor(cv2.resize(frames[frame_index], (16, 16)), cv2.COLOR_BGR2HSV)
                np.testing.assert_array_equal(call.args[0][0], expected[top:bottom, 4:12])
            with np.load(cache) as saved:
                self.assertEqual(set(saved.files), {"7_start", "7_end"})

    @unittest.skipUnless(shutil.which("ffmpeg"), "Synthetic video tools unavailable")
    def test_actual_variable_rate_decode_cannot_publish_grid_mismatched_pixels(self):
        frames = np.concatenate([np.full((4, 32, 32, 3), [0, 0, 255], dtype=np.uint8),
                                 np.full((4, 32, 32, 3), [255, 0, 0], dtype=np.uint8)])
        with tempfile.TemporaryDirectory(prefix="aim-stitch-vfr-") as directory:
            source = Path(directory) / "synthetic.mov"
            cache = Path(directory) / "synthetic.npz"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", "32x32", "-r", "10", "-i", "pipe:0", "-vf",
                            "setpts='if(lt(N,5),N/(10*TB),(N-4)/TB+0.4/TB)'",
                            "-fps_mode", "vfr", "-c:v", "png", str(source)],
                           input=frames.tobytes(), check=True, capture_output=True, timeout=15)
            probe = (0.4, 16, 32, 32, 1, 4, (0, 0, 32, 32))
            ends = {7: {"probe_start": probe, "probe_end": probe}}
            stitch_tracks.appearance(source, {"frame_size": [32, 32]}, ends, cache)
            self.assertNotIn("hist_start", ends[7])
            self.assertNotIn("hist_end", ends[7])
            with np.load(cache) as saved:
                self.assertEqual(saved.files, [])


if __name__ == "__main__":
    unittest.main()
