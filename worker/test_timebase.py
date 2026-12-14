import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import torch

from worker import possession_events, shot_events, vision


class ObservationTimebaseTest(unittest.TestCase):
    def detect(self, fps, count, batch_size=4, class_id=0):
        frames = [(index / fps, np.zeros((20, 40, 3), dtype=np.uint8))
                  for index in range(count)]
        rows = [torch.tensor([[index if class_id == 0 else 1, 1,
                               index + 1 if class_id == 0 else 2, 2, 0.9, 0.9, class_id]])
                for index in range(count)]
        batches = [rows[start:start + batch_size] for start in range(0, count, batch_size)]
        modules = {"yolox": SimpleNamespace(),
                   "yolox.utils": SimpleNamespace(postprocess=Mock(side_effect=batches))}
        with patch.dict(sys.modules, modules), \
                patch.object(vision, "load_model", return_value=(
                    Mock(side_effect=lambda tensor: torch.zeros((tensor.shape[0], 1, 9))), 4, 40)), \
                patch.object(vision, "preprocess", side_effect=lambda images, size, device: (
                    torch.zeros((len(images), 3, 1, 1)), 1.0)), \
                patch.object(vision, "read_frames", return_value=iter(frames)):
            return vision.detect_and_track(
                Path("synthetic.mp4"), {"width": 40, "height": 20, "duration": 9999},
                Path("unused.pth"), "synthetic", fps=fps, batch_size=batch_size,
                device="cpu", log=Mock())

    def test_observation_times_preserve_sample_grid_across_batches(self):
        for fps in (3, 10, 30, 60, 120, 240):
            with self.subTest(fps=fps):
                document = self.detect(fps, 7)
                self.assertEqual([time for time, _ in document["frames"]],
                                 [index / fps for index in range(7)])

    def test_high_rate_timestamps_round_trip_to_the_same_observation(self):
        document = json.loads(json.dumps(self.detect(120, 7), allow_nan=False))
        for index, (time, boxes) in enumerate(document["frames"]):
            with self.subTest(index=index):
                self.assertEqual(shot_events.shot_split.frame_at(document, time), boxes)

    def test_default_rate_preserves_all_frames_and_partial_batch_tail(self):
        document = self.detect(10, 7)
        self.assertEqual(document["fps"], 10)
        self.assertEqual([time for time, _ in document["frames"]],
                         [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6])
        self.assertEqual([boxes[0][1] for _, boxes in document["frames"]], list(range(7)))

    def test_track_span_and_observation_end_use_the_same_time(self):
        for fps in (30, 120):
            with self.subTest(fps=fps):
                document = self.detect(fps, 3, class_id=1)
                self.assertEqual(len(document["tracks"]), 1)
                track = next(iter(document["tracks"].values()))
                self.assertEqual(track["start"], document["frames"][0][0])
                self.assertEqual(track["end"], document["frames"][-1][0])
                self.assertEqual(track["frames"], 3)


class PossessionBoundaryTest(unittest.TestCase):
    def contact_document(self, indices, count=20, fps=10):
        referee = [2, 0, 0, 20, 20, 0.9, -1]
        ball = [0, 8, 8, 12, 12, 0.9, -1]
        return {"fps": fps, "frames": [
            [index / fps, [referee, ball] if index in indices else []]
            for index in range(count)
        ]}

    def test_referee_contact_before_window_cannot_supply_second_contact_frame(self):
        document = self.contact_document((11, 12))
        self.assertTrue(possession_events.P.ref_handled(document, 1.1, 1.2))
        self.assertFalse(possession_events.P.ref_handled(document, 1.15, 1.2))

    def test_turnover_lookback_arithmetic_cannot_include_previous_grid_frame(self):
        document = self.contact_document((2, 3), count=80)
        change = 6.3
        start, end = change - 6, change + 1.0
        self.assertEqual([time for time, boxes in document["frames"]
                          if start <= time <= end and boxes], [0.3])
        self.assertFalse(possession_events.P.ref_handled(document, start, end))

    def test_upper_boundary_keeps_the_final_observation_despite_grid_multiplication(self):
        document = self.contact_document((28, 29), count=35, fps=50)
        self.assertTrue(possession_events.P.ref_handled(document, 0.56, 0.58))

    def test_empty_and_outside_windows_cannot_supply_contact(self):
        document = self.contact_document((0, 1))
        for start, end in ((-2, -1), (2, 3), (0.15, 0.14)):
            with self.subTest(start=start, end=end):
                self.assertFalse(possession_events.P.ref_handled(document, start, end))
        self.assertFalse(possession_events.P.ref_handled({"fps": 10, "frames": []}, 0, 1))


if __name__ == "__main__":
    unittest.main()
