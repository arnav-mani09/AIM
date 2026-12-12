"""Synthetic crop-sheet checks; no film reads or output writes."""

from contextlib import ExitStack
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np
import player_stats


class PlayerCropIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.image = np.full((100, 100, 3), 127, dtype=np.uint8)
        self.cap = Mock()
        self.cap.set.return_value = True
        self.cap.read.return_value = (True, self.image)
        self.capture = self.stack.enter_context(patch.object(cv2, "VideoCapture", return_value=self.cap))
        self.write = self.stack.enter_context(patch.object(cv2, "imwrite", return_value=True))
        self.attrs = [{"t": 1, "box_t": 0.8, "player": "12", "team": "Valley",
                       "kind": "FG", "step": "own number", "box": [10, 10, 30, 30]}]

    def render(self, attrs=None):
        return player_stats.crops(self.attrs if attrs is None else attrs,
                                  Path("never-read.mp4"), Path("never-write.jpg"), frame_size=[100, 100])

    def test_valid_output_releases_capture(self):
        self.assertEqual(self.render(), self.attrs)
        self.cap.release.assert_called_once_with()
        self.write.assert_called_once()

    def test_rejected_seek_never_reads_or_publishes(self):
        self.cap.set.return_value = False
        self.assertEqual(self.render(), [])
        self.cap.read.assert_not_called()
        self.write.assert_not_called()
        self.cap.release.assert_called_once_with()

    def test_failed_reads_are_not_returned_as_rendered(self):
        self.cap.read.return_value = (False, None)
        self.assertEqual(self.render(), [])
        self.write.assert_not_called()
        self.cap.release.assert_called_once_with()

    def test_write_failure_is_not_reported_as_success(self):
        self.write.return_value = False
        with self.assertRaises(OSError):
            self.render()
        self.cap.release.assert_called_once_with()

    def test_render_failure_releases_capture(self):
        with patch.object(cv2, "resize", side_effect=RuntimeError("synthetic render failure")):
            with self.assertRaisesRegex(RuntimeError, "synthetic render failure"):
                self.render()
        self.cap.release.assert_called_once_with()
        self.write.assert_not_called()

    def test_skipped_frame_does_not_offset_tile_labels(self):
        second = dict(self.attrs[0], t=2, player="23")
        self.cap.read.side_effect = [(False, None), (True, self.image)]
        with patch.object(cv2, "putText", wraps=cv2.putText) as put_text:
            rendered = self.render(self.attrs + [second])
        self.assertEqual(rendered, [second])
        self.assertTrue(put_text.call_args_list[0].args[1].startswith("0 Val #23"))

    def test_clipped_box_overlay_uses_actual_crop_dimensions(self):
        self.attrs[0]["box"] = [0, 0, 20, 20]
        with patch.object(cv2, "rectangle", wraps=cv2.rectangle) as rectangle:
            self.render()
        self.assertEqual(rectangle.call_args_list[0].args[1:3], ((0, 0), (214, 214)))

    def test_different_source_resolution_preserves_crop_pixels(self):
        self.image[:] = np.arange(100, dtype=np.uint8)[None, :, None]
        self.render()
        expected = self.write.call_args.args[1].copy()
        self.cap.read.return_value = (True, cv2.resize(self.image, (200, 200), interpolation=cv2.INTER_NEAREST))
        self.render()
        np.testing.assert_array_equal(self.write.call_args.args[1], expected)

    def test_invalid_frame_size_rejected_before_capture(self):
        for frame_size in (None, [], [100], [0, 100], [True, 100], [100.0, 100]):
            with self.subTest(frame_size=frame_size), self.assertRaises(ValueError):
                player_stats.crops(self.attrs, Path("never-read.mp4"), Path("never-write.jpg"),
                                   frame_size=frame_size)
        self.capture.assert_not_called()

    def test_empty_selection_does_not_acquire_capture(self):
        self.assertEqual(self.render([]), [])
        self.capture.assert_not_called()
        self.write.assert_not_called()

    def test_sampling_does_not_mutate_global_random_state(self):
        original_state = player_stats.random.getstate()
        self.render()
        self.assertEqual(player_stats.random.getstate(), original_state)


if __name__ == "__main__":
    unittest.main()
