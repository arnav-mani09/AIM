"""Source-clock evidence checks using mocks and tiny generated videos."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import cv2
import numpy as np

try:
    from . import possession
except ImportError:
    import possession


class HolderFrameClockTest(unittest.TestCase):
    def capture(self, timestamp):
        capture = MagicMock()
        capture.isOpened.return_value = True
        capture.get.side_effect = lambda field: 10.0 if field == cv2.CAP_PROP_FPS else timestamp
        capture.set.return_value = True
        capture.grab.return_value = True
        capture.read.return_value = True, np.full((32, 32, 3), 180, dtype=np.uint8)
        return capture

    def document(self, times):
        return {"frame_size": [32, 32], "frames": [[time, []] for time in times]}

    def test_successful_seek_with_wrong_reported_clock_cannot_publish_colors(self):
        capture = self.capture(100.0)
        runs = [{"k": 0, "box": [0, 0, 32, 32]}]
        with patch.object(cv2, "VideoCapture", return_value=capture):
            with self.assertRaisesRegex(RuntimeError, "clock"):
                possession.read_holder_colors(self.document([1.0]), runs, "synthetic.mp4")
        self.assertNotIn("pix", runs[0])
        capture.release.assert_called_once()

    def test_nonfinite_negative_or_missing_frame_clock_cannot_publish_colors(self):
        for timestamp in (float("nan"), float("inf"), -1.0, None):
            with self.subTest(timestamp=timestamp):
                capture = self.capture(timestamp)
                runs = [{"k": 0, "box": [0, 0, 32, 32]}]
                with patch.object(cv2, "VideoCapture", return_value=capture):
                    with self.assertRaisesRegex(RuntimeError, "clock"):
                        possession.read_holder_colors(self.document([1.0]), runs, "synthetic.mp4")
                self.assertNotIn("pix", runs[0])
                capture.release.assert_called_once()

    def test_submillisecond_timestamp_reporting_roundoff_preserves_valid_colors(self):
        for timestamp in (999.5, 1000.0, 1000.5):
            with self.subTest(timestamp=timestamp):
                capture = self.capture(timestamp)
                runs = [{"k": 0, "box": [0, 0, 32, 32]}]
                with patch.object(cv2, "VideoCapture", return_value=capture):
                    possession.read_holder_colors(self.document([1.0]), runs, "synthetic.mp4")
                self.assertTrue(runs[0]["pix"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "Synthetic video tools unavailable")
    def test_actual_variable_rate_wrong_color_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix="aim-holder-vfr-") as directory:
            source = Path(directory) / "vfr.mov"
            red = np.full((4, 32, 32, 3), [0, 0, 255], dtype=np.uint8)
            blue = np.full((4, 32, 32, 3), [255, 0, 0], dtype=np.uint8)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", "32x32", "-r", "10", "-i", "pipe:0", "-vf",
                            "setpts='if(lt(N,5),N/(10*TB),(N-4)/TB+0.4/TB)'",
                            "-fps_mode", "vfr", "-c:v", "png", str(source)],
                           input=np.concatenate([red, blue]).tobytes(), check=True, capture_output=True, timeout=15)
            capture = cv2.VideoCapture(str(source))
            try:
                for index, timestamp, channel in ((1, 100.0, 2), (4, 400.0, 0)):
                    self.assertTrue(capture.set(cv2.CAP_PROP_POS_FRAMES, index))
                    success, image = capture.read()
                    self.assertTrue(success)
                    self.assertAlmostEqual(capture.get(cv2.CAP_PROP_POS_MSEC), timestamp)
                    self.assertGreater(image[:, :, channel].mean(), 200)
            finally:
                capture.release()
            runs = [{"k": 0, "box": [0, 0, 32, 32]}]
            with self.assertRaisesRegex(RuntimeError, "clock"):
                possession.read_holder_colors(self.document([0.4]), runs, source)
            self.assertNotIn("pix", runs[0])

    @unittest.skipUnless(shutil.which("ffmpeg"), "Synthetic video tools unavailable")
    def test_actual_constant_rate_controls_preserve_color_evidence(self):
        for rate in ("24", "25", "30", "30000/1001", "60000/1001"):
            with self.subTest(rate=rate), tempfile.TemporaryDirectory(prefix="aim-holder-cfr-") as directory:
                source = Path(directory) / "cfr.mp4"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                                f"color=c=red:s=32x32:r={rate}:d=8", "-c:v", "libx264",
                                "-threads", "1", str(source)], check=True, capture_output=True, timeout=15)
                runs = [{"k": index, "box": [0, 0, 32, 32]} for index in range(5)]
                possession.read_holder_colors(self.document([0.0, 0.1, 1.0, 3.4, 6.8]), runs, source)
                self.assertTrue(all(run.get("pix") for run in runs))


if __name__ == "__main__":
    unittest.main()
