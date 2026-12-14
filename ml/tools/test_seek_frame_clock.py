"""Reject clock-inconsistent seeks without film or detector inference."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np
import player_stats
import three_point


class SeekFrameClockTest(unittest.TestCase):
    def capture(self):
        capture = Mock()
        capture.set.return_value = True
        capture.read.return_value = True, np.full((32, 32, 3), [0, 0, 255], dtype=np.uint8)
        capture.get.side_effect = {cv2.CAP_PROP_FPS: 16 / 7, cv2.CAP_PROP_POS_FRAMES: 2.0,
                                   cv2.CAP_PROP_POS_MSEC: 100.0}.__getitem__
        return capture

    def color_check(self, capture, source="synthetic.mov"):
        centers = [cv2.cvtColor(np.uint8([[color]]), cv2.COLOR_BGR2LAB)[0, 0].tolist()
                   for color in ([0, 0, 255], [255, 0, 0])]
        with patch.object(cv2, "VideoCapture", return_value=capture):
            return player_stats.ColorCheck(Path(source), {"frame_size": [32, 32], "group_centers_lab": centers})

    def test_point_value_seek_rejects_successful_read_with_inconsistent_clock(self):
        capture = self.capture()
        self.assertIsNone(three_point.read_at(capture, "synthetic.mov", 0.4))
        self.assertEqual(capture.read.call_count, 2)
        capture.open.assert_called_once_with("synthetic.mov")

    def test_player_color_seek_rejects_inconsistent_clock_before_color_conversion(self):
        capture = self.capture()
        check = self.color_check(capture)
        with patch.object(cv2, "cvtColor", wraps=cv2.cvtColor) as convert:
            self.assertIsNone(check.group(0.4, [1, 0, 0, 32, 32, 0.9, 7]))
        convert.assert_not_called()

    def test_consistent_but_stale_seek_clock_cannot_supply_requested_frame(self):
        for reader in ("points", "player_color"):
            with self.subTest(reader=reader):
                capture = self.capture()
                capture.get.side_effect = {cv2.CAP_PROP_FPS: 10.0, cv2.CAP_PROP_POS_FRAMES: 2.0,
                                           cv2.CAP_PROP_POS_MSEC: 100.0}.__getitem__
                if reader == "points":
                    self.assertIsNone(three_point.read_at(capture, "synthetic.mov", 0.4))
                else:
                    self.assertIsNone(self.color_check(capture).group(0.4, [1, 0, 0, 32, 32, 0.9, 7]))

    def test_worker_retains_made_basket_but_not_points_from_rejected_seek(self):
        import test_point_geometry_integrity as geometry_tests

        fixture = geometry_tests.SyntheticGeometryCase()
        fixture.setUp()
        read_at = three_point.read_at
        with fixture.synthetic_frames() as capture:
            invalid_capture = self.capture()
            capture.set = invalid_capture.set
            capture.read = invalid_capture.read
            capture.get = invalid_capture.get
            capture.open = invalid_capture.open
            with patch.object(three_point, "read_at", read_at):
                result = fixture.worker_result()
        self.assertTrue(result["three_point"].startswith("ran:"))
        self.assertEqual(len(result["events"]), 1)
        self.assertTrue(result["events"][0]["made"])
        self.assertEqual(result["events"][0]["shot_type"], "fg_unknown")
        self.assertIsNone(result["box_score"]["valley"]["pts"])

    @unittest.skipUnless(shutil.which("ffmpeg"), "Synthetic video tools unavailable")
    def test_actual_variable_rate_seek_cannot_publish_wrong_red_frame(self):
        with tempfile.TemporaryDirectory(prefix="aim-seek-vfr-") as directory:
            source = Path(directory) / "vfr.mov"
            frames = np.concatenate([np.full((4, 32, 32, 3), [0, 0, 255], dtype=np.uint8),
                                     np.full((4, 32, 32, 3), [255, 0, 0], dtype=np.uint8)])
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                            "-s", "32x32", "-r", "10", "-i", "pipe:0", "-vf",
                            "setpts='if(lt(N,5),N/(10*TB),(N-4)/TB+0.4/TB)'",
                            "-fps_mode", "vfr", "-c:v", "png", str(source)],
                           input=frames.tobytes(), check=True, capture_output=True, timeout=15)
            for reader in ("points", "player_color"):
                with self.subTest(reader=reader):
                    capture = cv2.VideoCapture(str(source))
                    try:
                        if reader == "points":
                            self.assertIsNone(three_point.read_at(capture, source, 0.4))
                        else:
                            check = self.color_check(capture, source)
                            self.assertIsNone(check.group(0.4, [1, 0, 0, 32, 32, 0.9, 7]))
                    finally:
                        capture.release()

    @unittest.skipUnless(shutil.which("ffmpeg"), "Synthetic video tools unavailable")
    def test_actual_constant_rate_point_and_color_seeks_remain_available(self):
        for rate in ("24", "25", "30", "30000/1001", "60000/1001"):
            with self.subTest(rate=rate), tempfile.TemporaryDirectory(prefix="aim-seek-cfr-") as directory:
                source = Path(directory) / "cfr.mp4"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                                f"color=c=red:s=32x32:r={rate}:d=4", "-c:v", "libx264",
                                "-threads", "1", str(source)], check=True, capture_output=True, timeout=15)
                capture = cv2.VideoCapture(str(source))
                try:
                    check = self.color_check(capture, source)
                    for timestamp in (0.0, 0.1, 1.0, 3.4):
                        self.assertIsNotNone(three_point.read_at(capture, source, timestamp))
                        self.assertEqual(check.group(timestamp, [1, 0, 0, 32, 32, 0.9, 7]), 0)
                finally:
                    capture.release()


if __name__ == "__main__":
    unittest.main()
