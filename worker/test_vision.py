import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import torch

from worker import vision


class DetectorOutputTest(unittest.TestCase):
    def run_detector(self, batches, frame_count=2, batch_size=2):
        frames = [(index / 10, np.full((20, 40, 3), index, dtype=np.uint8))
                  for index in range(frame_count)]
        postprocess = Mock(side_effect=batches)
        modules = {"yolox": SimpleNamespace(), "yolox.utils": SimpleNamespace(postprocess=postprocess)}
        with patch.dict(sys.modules, modules), \
                patch.object(vision, "load_model", return_value=(
                    Mock(side_effect=lambda tensor: torch.zeros((tensor.shape[0], 1, 9))), 4, 40)), \
                patch.object(vision, "preprocess", side_effect=lambda images, size, device: (
                    torch.zeros((len(images), 3, 1, 1)), 0.5)), \
                patch.object(vision, "read_frames", return_value=iter(frames)):
            return vision.detect_and_track(Path("synthetic.mp4"), {"width": 40, "height": 20},
                                           Path("unused.pth"), "synthetic", batch_size=batch_size,
                                           device="cpu", log=Mock())

    def rows(self, *rows):
        return torch.tensor(rows, dtype=torch.float32)

    def test_missing_batch_output_is_not_silent_frame_loss(self):
        with self.assertRaisesRegex(RuntimeError, "batch"):
            self.run_detector([[None]])

    def test_extra_batch_output_is_not_silently_ignored(self):
        with self.assertRaisesRegex(RuntimeError, "batch"):
            self.run_detector([[None, None, None]])

    def test_empty_output_batch_is_not_success(self):
        with self.assertRaisesRegex(RuntimeError, "batch"):
            self.run_detector([[]])

    def test_nonfinite_rows_never_reach_tracker_or_json(self):
        for column in range(7):
            for value in (float("nan"), float("inf"), -float("inf")):
                with self.subTest(column=column, value=value):
                    row = [1, 1, 8, 8, 0.9, 0.9, 0]
                    row[column] = value
                    with patch.object(vision.sv, "ByteTrack") as tracker:
                        with self.assertRaisesRegex(RuntimeError, "detector"):
                            self.run_detector([[self.rows(row), None]])
                        tracker.return_value.update_with_detections.assert_not_called()

    def test_fractional_class_is_not_silently_reclassified(self):
        with self.assertRaisesRegex(RuntimeError, "detector"):
            self.run_detector([[self.rows([1, 1, 8, 8, 0.9, 0.9, 0.5]), None]])

    def test_invalid_geometry_and_confidence_are_not_published(self):
        rows = ([8, 1, 1, 8, 0.9, 0.9, 0], [1, 8, 8, 1, 0.9, 0.9, 0],
                [1, 1, 1, 8, 0.9, 0.9, 0], [1, 1, 8, 8, 1.5, 0.9, 0],
                [1, 1, 8, 8, 0.9, -0.9, 0], [1, 1, 8, 8, 0.9, 1.5, 0],
                [1, 1, 8, 8, 0.9, 0.9, 4])
        for row in rows:
            with self.subTest(row=row):
                with self.assertRaisesRegex(RuntimeError, "detector"):
                    self.run_detector([[self.rows(row), None]])

    def test_malformed_row_shape_fails_explicitly(self):
        for rows in (torch.zeros((1, 6)), torch.zeros((0, 6)), torch.zeros((7,))):
            with self.subTest(shape=rows.shape):
                with self.assertRaisesRegex(RuntimeError, "detector"):
                    self.run_detector([[rows, None]])

    def test_valid_outputs_keep_frames_times_boxes_scores_and_track_spans(self):
        rows = self.rows([1, 1, 8, 8, 0.9, 0.9, 1],
                         [2, 2, 4, 4, 0.8, 0.5, 0],
                         [2, 1, 5, 8, 0.9, 0.9, 2],
                         [-1, 1, 6, 4, 0.9, 0.9, 3])
        document = self.run_detector([[rows, rows], [None]], frame_count=3)
        self.assertEqual([frame[0] for frame in document["frames"]], [0.0, 0.1, 0.2])
        self.assertEqual(document["frames"][2][1], [])
        expected = [[0, 4.0, 4.0, 8.0, 8.0, 0.4, -1],
                    [2, 4.0, 2.0, 10.0, 16.0, 0.81, -1],
                    [3, -2.0, 2.0, 12.0, 8.0, 0.81, -1],
                    [1, 2.0, 2.0, 16.0, 16.0, 0.81, 1]]
        self.assertEqual(document["frames"][0][1], expected)
        self.assertEqual(document["frames"][1][1], expected)
        self.assertEqual(document["frame_size"], [40, 20])
        self.assertEqual({key: document["tracks"]["1"][key] for key in ("start", "end", "frames")},
                         {"start": 0.0, "end": 0.1, "frames": 2})
        json.dumps(document, allow_nan=False)

    def test_none_and_empty_rows_both_preserve_empty_frames(self):
        document = self.run_detector([[None, torch.empty((0, 7))]])
        self.assertEqual(document["frames"], [[0.0, []], [0.1, []]])
        self.assertEqual(document["tracks"], {})

    def test_weak_player_continues_existing_track_without_starting_new_one(self):
        strong = self.rows([1, 1, 8, 8, 0.9, 0.9, 1])
        weak = self.rows([1, 1, 8, 8, 0.4, 0.5, 1], [12, 1, 18, 8, 0.4, 0.5, 1])
        document = self.run_detector([[strong, weak]])
        self.assertEqual(document["frames"][1][1], [[1, 2.0, 2.0, 16.0, 16.0, 0.2, 1]])
        self.assertEqual(document["tracks"]["1"]["frames"], 2)
        self.assertEqual(len(document["tracks"]), 1)


class ColorGroupEvidenceTest(unittest.TestCase):
    def test_identical_steady_colors_do_not_establish_two_teams(self):
        colors = {1: [[180, 128, 128]] * 5, 2: [[180, 128, 128]] * 7}
        self.assertEqual(vision.color_groups(colors), {
            "centers_lab": [], "track_group": {"1": "unsure", "2": "unsure"},
        })

    def test_short_distinct_track_does_not_rescue_identical_steady_centers(self):
        colors = {1: [[180, 128, 128]] * 5, 2: [[180, 128, 128]] * 5,
                  3: [[100, 160, 80]] * 2}
        self.assertEqual(vision.color_groups(colors), {
            "centers_lab": [],
            "track_group": {"1": "unsure", "2": "unsure", "3": "unsure"},
        })

    def test_distinct_steady_colors_retain_existing_cluster_semantics(self):
        colors = {1: [[180, 100, 160]] * 5, 2: [[100, 160, 80]] * 5,
                  3: [[180, 100, 160]] * 2}
        result = vision.color_groups(colors)
        self.assertEqual(len(result["centers_lab"]), 2)
        self.assertNotEqual(result["track_group"]["1"], result["track_group"]["2"])
        self.assertEqual(result["track_group"]["1"], result["track_group"]["3"])
        self.assertEqual({tuple(center) for center in result["centers_lab"]},
                         {(180.0, 100.0, 160.0), (100.0, 160.0, 80.0)})


class TorsoCropTest(unittest.TestCase):
    def test_negative_torso_bounds_cannot_sample_opposite_image_edge(self):
        image = np.zeros((20, 40, 3), dtype=np.uint8)
        self.assertIsNone(vision.torso_lab(image, [-20, 0, 0, 20]))
        self.assertIsNone(vision.torso_lab(image, [0, -20, 20, 0]))

    def test_partially_visible_torso_uses_visible_pixels(self):
        image = np.zeros((20, 40, 3), dtype=np.uint8)
        image[:, :5] = [255, 255, 255]
        expected = vision.torso_lab(image, [0, 0, 4, 20])
        np.testing.assert_array_equal(vision.torso_lab(image, [-10, 0, 10, 20]), expected)


class FrameDecodeTest(unittest.TestCase):
    def process(self, chunks, returncode=0):
        stream = Mock()
        stream.read.side_effect = chunks
        return SimpleNamespace(stdout=stream, wait=Mock(return_value=returncode),
                               poll=Mock(return_value=None), terminate=Mock(), kill=Mock())

    def decode(self, process):
        with patch.object(vision.subprocess, "Popen", return_value=process):
            return list(vision.read_frames(Path("synthetic.mp4"), 10, 2, 1))

    def test_nonzero_decoder_exit_never_counts_as_success(self):
        process = self.process([bytes(range(6)), b""], returncode=1)
        with self.assertRaisesRegex(RuntimeError, "decod"):
            self.decode(process)
        process.stdout.close.assert_called_once()
        process.wait.assert_called_once()

    def test_partial_frame_at_eof_never_silently_truncates(self):
        process = self.process([b"\x00\x01\x02", b"", b""])
        with self.assertRaisesRegex(RuntimeError, "frame"):
            self.decode(process)
        process.stdout.close.assert_called_once()

    def test_short_reads_are_assembled_without_losing_frames(self):
        process = self.process([b"\x00\x01", b"\x02", b"\x03\x04\x05", b"\x06\x07\x08\x09\x0a\x0b", b""])
        frames = self.decode(process)
        self.assertEqual([time for time, _ in frames], [0.0, 0.1])
        np.testing.assert_array_equal(frames[0][1], np.arange(6, dtype=np.uint8).reshape(1, 2, 3))
        np.testing.assert_array_equal(frames[1][1], np.arange(6, 12, dtype=np.uint8).reshape(1, 2, 3))
        process.terminate.assert_not_called()

    def test_empty_decode_is_not_a_successful_observation(self):
        process = self.process([b""])
        with self.assertRaisesRegex(RuntimeError, "frames"):
            self.decode(process)

    def test_closing_consumer_terminates_decoder_and_reaps_process(self):
        process = self.process([bytes(range(6))])
        with patch.object(vision.subprocess, "Popen", return_value=process):
            frames = vision.read_frames(Path("synthetic.mp4"), 10, 2, 1)
            next(frames)
            frames.close()
        process.stdout.close.assert_called_once()
        process.terminate.assert_called_once()
        process.wait.assert_called_once()

    def test_complete_frames_keep_existing_sampling_times(self):
        process = self.process([bytes(6), bytes([1]) * 6, bytes([2]) * 6, b""])
        frames = self.decode(process)
        self.assertEqual([time for time, _ in frames], [0.0, 0.1, 0.2])
        self.assertEqual([int(image[0, 0, 0]) for _, image in frames], [0, 1, 2])

    def test_pipe_read_failure_reaps_decoder_without_hiding_error(self):
        process = self.process([OSError("read failed")])
        with self.assertRaisesRegex(OSError, "read failed"):
            self.decode(process)
        process.stdout.close.assert_called_once()
        process.terminate.assert_called_once()
        process.wait.assert_called_once()

    def test_early_close_does_not_terminate_an_exited_decoder(self):
        process = self.process([bytes(6)])
        process.poll.return_value = 0
        with patch.object(vision.subprocess, "Popen", return_value=process):
            frames = vision.read_frames(Path("synthetic.mp4"), 10, 2, 1)
            next(frames)
            frames.close()
        process.terminate.assert_not_called()
        process.wait.assert_called_once()

    def test_early_close_kills_decoder_that_ignores_termination(self):
        process = self.process([bytes(6)])
        process.wait.side_effect = [vision.subprocess.TimeoutExpired("ffmpeg", 5), -9]
        with patch.object(vision.subprocess, "Popen", return_value=process):
            frames = vision.read_frames(Path("synthetic.mp4"), 10, 2, 1)
            next(frames)
            frames.close()
        process.terminate.assert_called_once_with()
        process.kill.assert_called_once_with()
        self.assertEqual(process.wait.call_count, 2)
        self.assertTrue(all(call.kwargs.get("timeout") == 5 for call in process.wait.call_args_list))

    def test_hung_decoder_after_eof_is_not_success(self):
        process = self.process([bytes(6), b""])
        process.wait.side_effect = [vision.subprocess.TimeoutExpired("ffmpeg", 5), 0]
        with self.assertRaisesRegex(RuntimeError, "decoder"):
            self.decode(process)
        process.kill.assert_called_once_with()
        self.assertEqual(process.wait.call_count, 2)

    def test_second_wait_timeout_is_bounded_and_not_success(self):
        process = self.process([bytes(6), b""])
        process.wait.side_effect = vision.subprocess.TimeoutExpired("ffmpeg", 5)
        with self.assertRaisesRegex(RuntimeError, "decoder"):
            self.decode(process)
        process.kill.assert_called_once_with()
        self.assertEqual(process.wait.call_count, 2)

    def test_close_failure_does_not_replace_primary_read_error(self):
        process = self.process([OSError("primary read failure")])
        process.stdout.close.side_effect = OSError("secondary close failure")
        with self.assertRaisesRegex(OSError, "primary read failure"):
            self.decode(process)
        process.terminate.assert_called_once_with()
        process.wait.assert_called_once_with(timeout=5)

    def test_process_exit_race_does_not_replace_primary_read_error(self):
        process = self.process([OSError("primary read failure")])
        process.terminate.side_effect = ProcessLookupError("already exited")
        with self.assertRaisesRegex(OSError, "primary read failure"):
            self.decode(process)
        process.wait.assert_called_once_with(timeout=5)

    def test_close_failure_still_reaps_and_rejects_normal_completion(self):
        process = self.process([bytes(6), b""])
        process.stdout.close.side_effect = OSError("close failure")
        with self.assertRaisesRegex(OSError, "close failure"):
            self.decode(process)
        process.wait.assert_called_once_with(timeout=5)

    def test_kill_exit_race_still_reaps_and_preserves_primary_error(self):
        process = self.process([OSError("primary read failure")])
        process.wait.side_effect = [vision.subprocess.TimeoutExpired("ffmpeg", 5), -9]
        process.kill.side_effect = ProcessLookupError("already exited")
        with self.assertRaisesRegex(OSError, "primary read failure"):
            self.decode(process)
        self.assertEqual(process.wait.call_count, 2)


if __name__ == "__main__":
    unittest.main()
