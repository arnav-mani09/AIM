"""Static model outputs through actual CPU YOLOX postprocessing; no inference."""

from pathlib import Path
import json
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
import torch
from yolox.utils import postprocess as actual_postprocess

from worker import vision


class RawDetectorOutputTest(unittest.TestCase):
    def raw(self, count=2):
        predictions = torch.zeros((count, 2, 9))
        predictions[:, :, :4] = torch.tensor([10, 10, 4, 4])
        return predictions

    def detect(self, outputs, count=2):
        model = Mock(side_effect=outputs)
        self.postprocess = Mock(wraps=actual_postprocess)
        modules = {"yolox.utils": SimpleNamespace(postprocess=self.postprocess)}
        frames = [(index / 10, np.zeros((20, 40, 3), dtype=np.uint8)) for index in range(count)]
        with patch.dict(sys.modules, modules), \
                patch.object(vision, "load_model", return_value=(model, 4, 40)), \
                patch.object(vision, "preprocess", side_effect=lambda images, size, device: (
                    torch.zeros((len(images), 3, 1, 1)), 1.0)), \
                patch.object(vision, "read_frames", return_value=iter(frames)):
            return vision.detect_and_track(Path("synthetic.mp4"), {"width": 40, "height": 20},
                                           Path("unused.pth"), "synthetic", batch_size=2,
                                           device="cpu", log=Mock())

    def test_nonfinite_raw_background_cannot_be_hidden_as_empty_frames(self):
        for column in range(9):
            for value in (float("nan"), float("inf"), -float("inf")):
                with self.subTest(column=column, value=value):
                    predictions = self.raw()
                    predictions[0, 0, column] = value
                    self.assertEqual(actual_postprocess(predictions.clone(), 4, 0.1, 0.45), [None, None])
                    with patch.object(vision.sv, "ByteTrack") as tracker:
                        with self.assertRaisesRegex(RuntimeError, "raw detector"):
                            self.detect([predictions])
                        self.postprocess.assert_not_called()
                        tracker.return_value.update_with_detections.assert_not_called()

    def test_raw_shape_and_batch_mismatch_are_rejected_before_postprocessing(self):
        for shape in ((2, 9), (1, 1, 9), (3, 1, 9), (2, 1, 8), (2, 1, 10), (2, 1, 1, 9)):
            with self.subTest(shape=shape):
                with self.assertRaisesRegex(RuntimeError, "raw detector"):
                    self.detect([torch.zeros(shape)])
                self.postprocess.assert_not_called()

    def test_non_tensor_or_non_floating_raw_output_is_rejected(self):
        for predictions in (None, [], {"predictions": self.raw()}, self.raw().to(torch.int64),
                            self.raw().to(torch.complex64)):
            with self.subTest(kind=type(predictions), dtype=getattr(predictions, "dtype", None)):
                with self.assertRaisesRegex(RuntimeError, "raw detector"):
                    self.detect([predictions])
                self.postprocess.assert_not_called()

    def test_overflow_during_float32_conversion_is_rejected_before_postprocessing(self):
        predictions = self.raw().double()
        predictions[0, 0, 0] = 1e100
        self.assertTrue(torch.isfinite(predictions).all())
        with self.assertRaisesRegex(RuntimeError, "raw detector"):
            self.detect([predictions])
        self.postprocess.assert_not_called()

    def test_invalid_raw_probabilities_cannot_hide_below_cutoff(self):
        for column in range(4, 9):
            for value in (-0.1, 1.1):
                with self.subTest(column=column, value=value):
                    predictions = self.raw()
                    predictions[0, 0, column] = value
                    self.assertEqual(actual_postprocess(predictions.clone(), 4, 0.1, 0.45), [None, None])
                    with self.assertRaisesRegex(RuntimeError, "raw detector"):
                        self.detect([predictions])
                    self.postprocess.assert_not_called()

    def test_invalid_unselected_class_probability_cannot_hide_behind_valid_maximum(self):
        for column in (6, 7, 8):
            with self.subTest(column=column):
                predictions = self.raw()
                predictions[0, 0, 4:6] = 0.9
                predictions[0, 0, column] = -0.1
                self.assertIsNotNone(actual_postprocess(predictions.clone(), 4, 0.1, 0.45)[0])
                with self.assertRaisesRegex(RuntimeError, "raw detector"):
                    self.detect([predictions])
                self.postprocess.assert_not_called()

    def test_probability_endpoints_remain_valid_without_changing_cutoffs(self):
        predictions = self.raw()
        predictions[0, 0, 4:6] = 1.0
        document = self.detect([predictions])
        self.assertEqual(document["frames"], [[0.0, [[0, 8.0, 8.0, 12.0, 12.0, 1.0, -1]]], [0.1, []]])

    def test_box_serialization_cannot_collapse_valid_geometry(self):
        for class_id in range(4):
            for width, height in ((0.02, 0.02), (0.02, 4.0), (4.0, 0.02)):
                with self.subTest(class_id=class_id, width=width, height=height):
                    predictions = self.raw()
                    predictions[0, 0, :4] = torch.tensor([10.01, 10.01, width, height])
                    predictions[0, 0, 4] = 0.9
                    predictions[0, 0, 5 + class_id] = 0.9
                    document = self.detect([predictions])
                    boxes = document["frames"][0][1]
                    self.assertEqual(len(boxes), 1)
                    box = json.loads(json.dumps(boxes, allow_nan=False))[0]
                    self.assertEqual(box[0], class_id)
                    self.assertGreater(box[3], box[1], "Published box lost its positive width")
                    self.assertGreater(box[4], box[2], "Published box lost its positive height")
                    self.assertEqual(box[5], 0.81)
                    self.assertEqual(box[6], 1 if class_id == 1 else -1)

    def test_narrow_serialized_boxes_preserve_unrounded_coordinates(self):
        predictions = self.raw()
        predictions[0, 0, :4] = torch.tensor([10.01, 10.01, 0.02, 4.0])
        predictions[0, 0, 4] = 0.9
        predictions[0, 0, 8] = 0.9
        expected = actual_postprocess(predictions.clone(), 4, 0.1, 0.45)[0][0, :4].tolist()
        document = self.detect([predictions])
        self.assertEqual(document["frames"][0][1][0][1:5], expected)

    def test_finite_low_confidence_predictions_preserve_empty_observations(self):
        document = self.detect([self.raw()])
        self.assertEqual(document["frames"], [[0.0, []], [0.1, []]])
        self.assertEqual(document["tracks"], {})

    def test_valid_empty_proposal_axis_preserves_empty_observations(self):
        document = self.detect([torch.zeros((2, 0, 9))])
        self.assertEqual(document["frames"], [[0.0, []], [0.1, []]])

    def test_valid_real_postprocessing_preserves_boxes_scores_and_partial_batch(self):
        first, tail = self.raw(), self.raw(1)
        for predictions in (first, tail):
            predictions[:, :, 4] = 0.9
            predictions[:, :, 5] = 0.9
        document = self.detect([first, tail], count=3)
        self.assertEqual([time for time, boxes in document["frames"]], [0.0, 0.1, 0.2])
        self.assertEqual([boxes for time, boxes in document["frames"]],
                         [[[0, 8.0, 8.0, 12.0, 12.0, 0.81, -1]]] * 3)
        self.assertEqual(self.postprocess.call_count, 2)


if __name__ == "__main__":
    unittest.main()
