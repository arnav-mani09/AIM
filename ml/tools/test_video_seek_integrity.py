"""Failed seeks must not supply another frame as point-value or color evidence."""

from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

import player_stats
import three_point


class VideoSeekIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.image = np.zeros((20, 20, 3), dtype=np.uint8)
        self.capture = Mock()
        self.capture.read.return_value = (True, self.image)
        self.capture.get.side_effect = {cv2.CAP_PROP_FPS: 10.0, cv2.CAP_PROP_POS_FRAMES: 126.0,
                                        cv2.CAP_PROP_POS_MSEC: 12500.0}.__getitem__

    def test_repeated_failed_seek_never_reads_stale_frame(self):
        self.capture.set.return_value = False
        self.assertIsNone(three_point.read_at(self.capture, "synthetic.mp4", 12.5))
        self.capture.read.assert_not_called()
        self.capture.open.assert_called_once_with("synthetic.mp4")
        self.assertEqual(self.capture.set.call_count, 2)

    def test_failed_seek_reopens_and_retries_before_reading(self):
        self.capture.set.side_effect = [False, True]
        self.assertIs(three_point.read_at(self.capture, "synthetic.mp4", 12.5), self.image)
        self.capture.open.assert_called_once_with("synthetic.mp4")
        self.capture.read.assert_called_once_with()
        self.assertEqual(self.capture.set.call_count, 2)
        self.capture.set.assert_called_with(cv2.CAP_PROP_POS_MSEC, 12500)

    def test_failed_read_then_failed_seek_cannot_use_later_stale_frame(self):
        self.capture.set.side_effect = [True, False]
        self.capture.read.side_effect = [(False, None), (True, self.image)]
        self.assertIsNone(three_point.read_at(self.capture, "synthetic.mp4", 12.5))
        self.capture.read.assert_called_once_with()
        self.capture.open.assert_called_once_with("synthetic.mp4")

    def test_successful_seek_preserves_frame_without_reopening(self):
        self.capture.set.return_value = True
        self.assertIs(three_point.read_at(self.capture, "synthetic.mp4", 12.5), self.image)
        self.capture.read.assert_called_once_with()
        self.capture.open.assert_not_called()

    def test_existing_read_retry_remains_bounded(self):
        self.capture.set.return_value = True
        self.capture.read.side_effect = [(False, None), (False, None)]
        self.assertIsNone(three_point.read_at(self.capture, "synthetic.mp4", 12.5))
        self.assertEqual(self.capture.read.call_count, 2)
        self.capture.open.assert_called_once_with("synthetic.mp4")

    def color_check(self):
        with patch.object(cv2, "VideoCapture", return_value=self.capture):
            return player_stats.ColorCheck(Path("synthetic.mp4"), {
                "frame_size": [20, 20], "group_centers_lab": [[0, 128, 128], [255, 128, 128]],
            })

    def test_color_failed_seek_is_unavailable_without_reading(self):
        self.capture.set.return_value = False
        with patch.object(cv2, "cvtColor", wraps=cv2.cvtColor) as convert:
            self.assertIsNone(self.color_check().group(12.5, [1, 0, 0, 20, 20, 0.9, 7]))
        self.capture.read.assert_not_called()
        convert.assert_not_called()

    def test_color_successful_seek_preserves_existing_group(self):
        self.capture.set.return_value = True
        self.assertEqual(self.color_check().group(12.5, [1, 0, 0, 20, 20, 0.9, 7]), 0)
        self.capture.set.assert_called_once_with(cv2.CAP_PROP_POS_MSEC, 12500)
        self.capture.read.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
