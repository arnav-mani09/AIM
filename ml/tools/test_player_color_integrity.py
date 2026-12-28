"""Synthetic color-boundary and capture-lifetime checks with network denied."""

from contextlib import ExitStack
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import Mock, patch


def forbid_network(*args, **kwargs):
    raise AssertionError("Network access is forbidden in color integrity tests")


with patch.object(socket, "socket", forbid_network), \
        patch.object(socket, "create_connection", forbid_network), \
        patch.object(socket, "getaddrinfo", forbid_network):
    import cv2
    import numpy as np
    import player_stats


class PlayerColorIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        for name in ("socket", "create_connection", "getaddrinfo"):
            self.stack.enter_context(patch.object(socket, name, forbid_network))
        self.image = np.zeros((20, 20, 3), dtype=np.uint8)
        self.doc = {"frame_size": [20, 20], "group_centers_lab": [[0, 128, 128], [255, 128, 128]]}
        self.cap = Mock()
        self.cap.read.return_value = (True, self.image)
        self.source_frame = 0

        def seek(field, value):
            self.source_frame = round(value / 100)
            return True

        self.cap.set.side_effect = seek
        self.cap.get.side_effect = lambda field: {
            cv2.CAP_PROP_FPS: 10.0, cv2.CAP_PROP_POS_FRAMES: self.source_frame + 1,
            cv2.CAP_PROP_POS_MSEC: self.source_frame * 100,
        }[field]
        self.capture = self.stack.enter_context(patch.object(cv2, "VideoCapture", return_value=self.cap))

    def check(self):
        return player_stats.ColorCheck(Path("never-open.mp4"), self.doc)

    def test_negative_upper_crop_indices_cannot_read_foreign_pixels(self):
        for coords in ((-20, 0, -4, 20), (0, -20, 20, -4), (-20, -20, -4, -4)):
            with self.subTest(coords=coords):
                self.assertIsNone(self.check().group(1, [1, *coords, 0.9, 7]))

    def test_other_empty_and_inverted_crops_remain_unknown(self):
        for coords in ((21, 0, 40, 20), (0, 21, 20, 40), (8, 0, 8, 20),
                       (0, 8, 20, 8), (16, 0, 4, 20), (0, 16, 20, 4)):
            with self.subTest(coords=coords):
                self.assertIsNone(self.check().group(1, [1, *coords, 0.9, 7]))

    def test_valid_and_partially_clipped_crops_preserve_exact_pixels(self):
        self.image[:] = np.arange(20, dtype=np.uint8)[None, :, None]
        for coords in ((2, 2, 18, 18), (-8, -2, 16, 18), (8, 8, 28, 28)):
            with self.subTest(coords=coords):
                x0, y0, x1, y1 = coords
                width, height = x1 - x0, y1 - y0
                expected = self.image[max(0, y0 + int(0.15 * height)):y0 + int(0.5 * height),
                                      max(0, x0 + int(0.25 * width)):x1 - int(0.25 * width)]
                with patch.object(cv2, "cvtColor", wraps=cv2.cvtColor) as convert:
                    self.assertIn(self.check().group(1.25, [1, *coords, 0.9, 7]), (0, 1, None))
                np.testing.assert_array_equal(convert.call_args.args[0], expected)
                self.cap.set.assert_called_with(cv2.CAP_PROP_POS_MSEC, 1250)

    def test_clear_in_frame_colors_and_ambiguous_color_keep_threshold(self):
        for brightness, expected in ((0, 0), (255, 1), (128, None)):
            with self.subTest(brightness=brightness):
                self.image[:] = brightness
                self.assertEqual(self.check().group(1, [1, 0, 0, 20, 20, 0.9, 7]), expected)

    def test_identical_exact_color_references_abstain_in_both_orders(self):
        color = cv2.cvtColor(self.image, cv2.COLOR_BGR2LAB)[0, 0].tolist()
        for centers in ([color, color], list(reversed([color, color]))):
            with self.subTest(centers=centers):
                self.doc["group_centers_lab"] = centers
                self.assertIsNone(self.check().group(1, [1, 0, 0, 20, 20, 0.9, 7]))

    def test_invalid_color_references_reject_before_capture(self):
        valid = [0, 128, 128]
        for centers in (None, [], [valid], [valid] * 3, [valid, [0]],
                        [valid, [float("nan"), 128, 128]],
                        [valid, [float("inf"), 128, 128]],
                        [valid, [float("-inf"), 128, 128]],
                        [valid, [True, 128, 128]], [valid, ["0", 128, 128]],
                        [valid, [-1, 128, 128]], [valid, [256, 128, 128]]):
            with self.subTest(centers=centers):
                self.doc["group_centers_lab"] = centers
                self.capture.reset_mock()
                with self.assertRaises(ValueError):
                    self.check()
                self.capture.assert_not_called()

    def test_reference_order_swaps_clear_group_without_changing_uncertainty(self):
        self.assertEqual(self.check().group(1, [1, 0, 0, 20, 20, 0.9, 7]), 0)
        self.doc["group_centers_lab"].reverse()
        self.assertEqual(self.check().group(1, [1, 0, 0, 20, 20, 0.9, 7]), 1)

    def test_failed_read_remains_unknown(self):
        self.cap.read.return_value = (False, None)
        self.assertIsNone(self.check().group(1, [1, 0, 0, 20, 20, 0.9, 7]))

    def test_larger_source_frame_uses_tracks_coordinate_space(self):
        self.image[:] = 255
        self.image[3:10, 12:18] = 0
        native = cv2.resize(self.image, (40, 40), interpolation=cv2.INTER_NEAREST)
        self.cap.read.return_value = (True, native)
        self.assertEqual(self.check().group(1, [1, 10, 0, 20, 20, 0.9, 7]), 0)

    def test_smaller_source_frame_does_not_make_visible_torso_empty(self):
        self.cap.read.return_value = (True, np.full((10, 10, 3), 255, dtype=np.uint8))
        self.assertEqual(self.check().group(1, [1, 10, 0, 20, 20, 0.9, 7]), 1)

    def test_aligned_source_retains_exact_crop_without_resize(self):
        with patch.object(cv2, "resize", wraps=cv2.resize) as resize:
            self.assertEqual(self.check().group(1, [1, 0, 0, 20, 20, 0.9, 7]), 0)
        resize.assert_not_called()

    def test_invalid_tracks_size_rejected_before_capture_acquisition(self):
        for size in (None, [], [20], [20, 20, 3], [0, 20], [-1, 20],
                     [True, 20], [20.0, 20], [20, "20"]):
            with self.subTest(size=size):
                self.doc["frame_size"] = size
                with self.assertRaises(ValueError):
                    self.check()
                self.capture.assert_not_called()

    def attribute_inputs(self, shots):
        game = Mock(doc=self.doc)
        self.stack.enter_context(patch.object(player_stats, "Game", return_value=game))
        self.stack.enter_context(patch.object(player_stats, "jersey_groups", return_value={0: "Valley", 1: "Opponent"}))
        payloads = {
            player_stats.GAMES: '{"games": [{"id": "synthetic"}]}',
            Path("synthetic.v4.split.json"): json.dumps({"shots": shots}),
            player_stats.JERSEYS / "synthetic.v4.players-all.json": json.dumps({
                "0#12": {"team": 0, "number": "12", "tracks": [7]}}),
        }
        self.stack.enter_context(patch.object(Path, "read_text", autospec=True,
                                             side_effect=lambda path: payloads[path]))
        self.stack.enter_context(patch.object(Path, "exists", return_value=False))
        return self.stack.enter_context(patch.object(player_stats, "find_shooter", return_value=(
            "7", "gather", 0, [1, 0, 0, 20, 20, 0.9, 7])))

    def test_attribute_releases_capture_and_preserves_valid_output(self):
        self.attribute_inputs([{"t": 1, "team": "Valley", "kind": "FT", "made": True}])
        result = player_stats.attribute(Path("synthetic.v4.json"), Path("never-open.mp4"))
        self.assertEqual(result, [{
            "t": 1, "team": "Valley", "kind": "FT", "made": True,
            "points_value": 1, "pts": 1, "shooter_track": "7", "shooter_from": "gather",
            "player": "12", "player_key": "0#12", "step": "own number", "confidence": 0.85,
            "box": [0, 0, 20, 20], "box_t": 0,
        }])
        self.cap.release.assert_called_once_with()

    def test_attribute_releases_capture_with_empty_or_skipped_shots(self):
        for shots in ([], [{"kind": "warmup"}]):
            with self.subTest(shots=shots), ExitStack() as stack:
                self.cap.reset_mock()
                original_stack = self.stack
                self.stack = stack
                try:
                    self.attribute_inputs(shots)
                    self.assertEqual(player_stats.attribute(Path("synthetic.v4.json"), Path("never-open.mp4")), [])
                    self.cap.release.assert_called_once_with()
                finally:
                    self.stack = original_stack

    def test_attribute_releases_capture_on_shooter_exception(self):
        find = self.attribute_inputs([{"t": 1, "team": "Valley", "kind": "FT", "made": True}])
        find.side_effect = RuntimeError("synthetic shooter failure")
        with self.assertRaisesRegex(RuntimeError, "synthetic shooter failure"):
            player_stats.attribute(Path("synthetic.v4.json"), Path("never-open.mp4"))
        self.cap.release.assert_called_once_with()

    def test_attribute_releases_capture_on_read_exception(self):
        find = self.attribute_inputs([{"t": 1, "team": "Valley", "kind": "FT", "made": True}])
        find.side_effect = lambda game, shot, three, team, check: check.group(1, [1, 0, 0, 20, 20, 0.9, 7])
        self.cap.read.side_effect = RuntimeError("synthetic read failure")
        with self.assertRaisesRegex(RuntimeError, "synthetic read failure"):
            player_stats.attribute(Path("synthetic.v4.json"), Path("never-open.mp4"))
        self.cap.release.assert_called_once_with()

    def test_attribute_releases_capture_on_conversion_exception(self):
        find = self.attribute_inputs([{"t": 1, "team": "Valley", "kind": "FT", "made": True}])
        find.side_effect = lambda game, shot, three, team, check: check.group(1, [1, 0, 0, 20, 20, 0.9, 7])
        with patch.object(cv2, "cvtColor", side_effect=RuntimeError("synthetic conversion failure")):
            with self.assertRaisesRegex(RuntimeError, "synthetic conversion failure"):
                player_stats.attribute(Path("synthetic.v4.json"), Path("never-open.mp4"))
        self.cap.release.assert_called_once_with()

    def test_attribute_without_video_does_not_acquire_capture(self):
        self.attribute_inputs([])
        self.assertEqual(player_stats.attribute(Path("synthetic.v4.json")), [])
        self.capture.assert_not_called()

    def test_invalid_centers_do_not_leave_acquired_capture(self):
        self.doc["group_centers_lab"] = [[0]]
        with self.assertRaises(ValueError):
            self.check()
        self.assertEqual(self.capture.call_count, self.cap.release.call_count)


if __name__ == "__main__":
    unittest.main()
