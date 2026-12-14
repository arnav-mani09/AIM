"""Offline synthetic checks for the prototype jersey crop boundary."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

try:
    from . import jersey_numbers
except ImportError:
    import jersey_numbers


class JerseyCropIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.capture = Mock()
        self.position = -1
        self.frame = np.arange(20 * 20 * 3, dtype=np.uint8).reshape(20, 20, 3)

        def seek(field, target):
            self.position = target - 1
            return True

        def grab():
            self.position += 1
            return True

        self.capture.set.side_effect = seek
        self.capture.grab.side_effect = grab
        self.capture.retrieve.side_effect = lambda: (True, self.frame)
        self.capture.get.side_effect = lambda field: {
            cv2.CAP_PROP_FPS: 10.0,
            cv2.CAP_PROP_POS_FRAMES: self.position + 1,
            cv2.CAP_PROP_POS_MSEC: self.position * 100,
        }[field]
        opened = patch.object(cv2, "VideoCapture", return_value=self.capture)
        opened.start()
        self.addCleanup(opened.stop)

    def cut(self, rect=(2, 2, 18, 18), target=4):
        return jersey_numbers._cut(("never-open.mp4", 10.0, [(target, "7", rect)]))

    def test_valid_crop_preserves_pixels_time_and_releases_capture(self):
        with patch.object(cv2, "imencode", wraps=cv2.imencode) as encode:
            result = self.cut()
        self.assertEqual(result[0][:2], ("7", 0.4))
        np.testing.assert_array_equal(encode.call_args.args[1], self.frame[2:18, 2:18])
        self.capture.release.assert_called_once()

    def test_outside_negative_upper_bounds_cannot_read_unrelated_pixels(self):
        for rect in ((-20, 0, -4, 20), (0, -20, 20, -4)):
            with self.subTest(rect=rect):
                self.assertEqual(self.cut(rect), [])

    def test_failed_seek_cannot_be_replaced_by_stale_successful_retrieve(self):
        self.capture.set.side_effect = lambda *args: False
        self.assertEqual(self.cut(), [])
        self.capture.retrieve.assert_not_called()

    def test_failed_grab_cannot_reuse_the_previous_frame(self):
        self.capture.grab.side_effect = lambda: False
        self.assertEqual(self.cut(), [])

    def test_inconsistent_decoded_clock_cannot_publish_a_crop(self):
        self.capture.get.side_effect = lambda field: {
            cv2.CAP_PROP_FPS: 10.0,
            cv2.CAP_PROP_POS_FRAMES: 5.0,
            cv2.CAP_PROP_POS_MSEC: 100.0,
        }[field]
        self.assertEqual(self.cut(), [])

    def test_consistent_but_wrong_frame_cannot_publish_a_crop(self):
        self.capture.get.side_effect = lambda field: {
            cv2.CAP_PROP_FPS: 10.0,
            cv2.CAP_PROP_POS_FRAMES: 2.0,
            cv2.CAP_PROP_POS_MSEC: 100.0,
        }[field]
        self.assertEqual(self.cut(), [])

    def test_encoder_failure_cannot_publish_invalid_bytes(self):
        with patch.object(cv2, "imencode", return_value=(False, None)):
            self.assertEqual(self.cut(), [])

    def test_capture_released_when_encoding_raises(self):
        with patch.object(cv2, "imencode", side_effect=RuntimeError("encoding failed")):
            with self.assertRaisesRegex(RuntimeError, "encoding failed"):
                self.cut()
        self.capture.release.assert_called_once()

    def test_duplicate_targets_reuse_only_the_verified_frame(self):
        wants = [(4, "7", (2, 2, 18, 18)), (4, "8", (4, 4, 10, 10)), (6, "7", (2, 2, 18, 18))]
        result = jersey_numbers._cut(("never-open.mp4", 10.0, wants))
        self.assertEqual([(track, time) for track, time, _ in result], [("7", 0.4), ("8", 0.4), ("7", 0.6)])
        self.assertEqual(self.capture.retrieve.call_count, 2)
        self.capture.release.assert_called_once()

    def test_empty_selection_writes_empty_artifact_without_workers(self):
        with tempfile.TemporaryDirectory() as directory:
            tracks = Path(directory) / "tracks.json"
            tracks.write_text('{"frames": [], "tracks": {}}')
            with patch.object(jersey_numbers, "OUT", Path(directory) / "out"), \
                    patch.object(jersey_numbers, "Pool") as pool:
                output = jersey_numbers.make_crops(tracks, Path("never-open.mp4"))
            self.assertTrue(output.exists())
            pool.assert_not_called()
        self.capture.release.assert_called_once()

    def test_invalid_source_rate_cannot_start_crop_workers(self):
        for fps in (0, -1, float("nan"), float("inf")):
            with self.subTest(fps=fps), tempfile.TemporaryDirectory() as directory:
                tracks = Path(directory) / "tracks.json"
                tracks.write_text('{"frames": [], "tracks": {}}')
                self.capture.get.side_effect = lambda field: fps
                with patch.object(jersey_numbers, "Pool") as pool:
                    with self.assertRaisesRegex(ValueError, "frame rate"):
                        jersey_numbers.make_crops(tracks, Path("never-open.mp4"))
                pool.assert_not_called()


if __name__ == "__main__":
    unittest.main()
