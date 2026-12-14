import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import possession


class HolderVideoReaderTest(unittest.TestCase):
    def setUp(self):
        self.doc = {"frame_size": [20, 20], "frames": [[0.0], [1.0], [40.0]]}
        self.runs = [{"k": 0, "box": [0, 0, 20, 20]}]
        self.capture = MagicMock()
        self.capture.isOpened.return_value = True
        self.capture.get.side_effect = lambda field: 10.0 if field == cv2.CAP_PROP_FPS else 0.0
        self.capture.set.return_value = True
        self.capture.grab.return_value = True
        self.capture.read.return_value = (True, np.full((20, 20, 3), 180, dtype=np.uint8))
        opener = patch.object(cv2, "VideoCapture", return_value=self.capture)
        opener.start()
        self.addCleanup(opener.stop)

    def test_success_preserves_pixels_and_releases_capture(self):
        possession.read_holder_colors(self.doc, self.runs, "synthetic.mp4")
        self.assertTrue(self.runs[0]["pix"])
        self.assertEqual(self.runs[0]["dark"], 0.0)
        self.capture.release.assert_called_once()

    def test_no_holds_releases_capture(self):
        possession.read_holder_colors(self.doc, [], "synthetic.mp4")
        self.capture.read.assert_not_called()
        self.capture.release.assert_called_once()

    def test_unopened_capture_is_released(self):
        self.capture.isOpened.return_value = False
        with self.assertRaises(RuntimeError):
            possession.read_holder_colors(self.doc, self.runs, "synthetic.mp4")
        self.capture.release.assert_called_once()

    def test_processing_exception_releases_capture(self):
        with patch.object(cv2, "cvtColor", side_effect=RuntimeError("pixel conversion failed")):
            with self.assertRaisesRegex(RuntimeError, "pixel conversion failed"):
                possession.read_holder_colors(self.doc, self.runs, "synthetic.mp4")
        self.capture.release.assert_called_once()

    def test_failed_read_does_not_publish_pixels_and_releases_capture(self):
        self.capture.read.return_value = (False, None)
        possession.read_holder_colors(self.doc, self.runs, "synthetic.mp4")
        self.assertNotIn("pix", self.runs[0])
        self.capture.release.assert_called_once()

    def test_failed_initial_seek_does_not_label_the_wrong_frame(self):
        self.runs[0]["k"] = 1
        self.capture.set.return_value = False
        with self.assertRaises(RuntimeError):
            possession.read_holder_colors(self.doc, self.runs, "synthetic.mp4")
        self.capture.read.assert_not_called()
        self.assertNotIn("pix", self.runs[0])
        self.capture.release.assert_called_once()

    def test_failed_jump_seek_does_not_label_the_wrong_frame(self):
        self.runs.append({"k": 2, "box": [0, 0, 20, 20]})
        self.capture.set.side_effect = lambda prop, frame: frame == 0
        with self.assertRaises(RuntimeError):
            possession.read_holder_colors(self.doc, self.runs, "synthetic.mp4")
        self.assertTrue(self.runs[0]["pix"])
        self.assertNotIn("pix", self.runs[1])
        self.capture.release.assert_called_once()

    def test_failed_grab_does_not_label_a_later_read_as_target(self):
        self.runs[0]["k"] = 1
        self.capture.grab.return_value = False
        with self.assertRaises(RuntimeError):
            possession.read_holder_colors(self.doc, self.runs, "synthetic.mp4")
        self.capture.read.assert_not_called()
        self.assertNotIn("pix", self.runs[0])
        self.capture.release.assert_called_once()

    def test_offscreen_torso_cannot_sample_the_opposite_image_edge(self):
        for box in ([-20, 0, 0, 20], [0, -20, 20, 0]):
            with self.subTest(box=box):
                runs = [{"k": 0, "box": box}]
                possession.read_holder_colors(self.doc, runs, "synthetic.mp4")
                self.assertNotIn("pix", runs[0])

    def test_partly_visible_torso_reads_only_visible_pixels(self):
        self.runs[0]["box"] = [-10, 0, 10, 20]
        possession.read_holder_colors(self.doc, self.runs, "synthetic.mp4")
        self.assertTrue(self.runs[0].get("pix"))


if __name__ == "__main__":
    unittest.main()
