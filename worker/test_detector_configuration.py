"""Synthetic detector configuration contracts; no model loading or decoding."""

from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

import numpy as np
import torch

from worker import vision


class DetectorConfigurationTest(unittest.TestCase):
    def detect(self, **overrides):
        options = {"fps": 10, "batch_size": 2, "device": "cpu", "log": Mock()}
        options.update(overrides)
        return vision.detect_and_track(
            Path("synthetic.mp4"), {"width": 40, "height": 20},
            Path("synthetic.pth"), "synthetic", **options,
        )

    def test_invalid_batch_sizes_rejected_before_model_or_decoder(self):
        for value in (0, -1, True, False, 1.5, "16", None, float("nan")):
            with self.subTest(value=value), patch.object(vision, "load_model") as model, \
                    patch.object(vision, "read_frames") as frames:
                with self.assertRaises(ValueError):
                    self.detect(batch_size=value)
                model.assert_not_called()
                frames.assert_not_called()

    def test_invalid_sampling_rates_rejected_before_model_or_decoder(self):
        for value in (0, -1, True, False, 1.5, "10", None, float("inf")):
            with self.subTest(value=value), patch.object(vision, "load_model") as model, \
                    patch.object(vision, "read_frames") as frames:
                with self.assertRaises(ValueError):
                    self.detect(fps=value)
                model.assert_not_called()
                frames.assert_not_called()

    def test_invalid_thresholds_rejected_before_model_or_decoder(self):
        defaults = {"ball": 0.2, "player": 0.1, "referee": 0.35, "rim": 0.5}
        invalid = [{}, [], "defaults", {**defaults, "unexpected": 0.1}]
        for key in defaults:
            missing = dict(defaults)
            missing.pop(key)
            invalid.append(missing)
            invalid.extend({**defaults, key: value} for value in
                           (-0.1, 1.1, True, None, "0.5", float("nan"), float("inf")))
        for cutoffs in invalid:
            with self.subTest(cutoffs=cutoffs), patch.object(vision, "load_model") as model, \
                    patch.object(vision, "read_frames") as frames:
                with self.assertRaises(ValueError):
                    self.detect(cutoffs=cutoffs)
                model.assert_not_called()
                frames.assert_not_called()

    def test_invalid_track_activation_rejected_before_model_or_decoder(self):
        for value in (-0.1, 1.1, True, None, "0.5", float("nan"), float("inf")):
            with self.subTest(value=value), patch.object(vision, "load_model") as model, \
                    patch.object(vision, "read_frames") as frames:
                with self.assertRaises(ValueError):
                    self.detect(new_track_score=value)
                model.assert_not_called()
                frames.assert_not_called()

    def test_dimensions_must_produce_a_nonempty_decoder_raster(self):
        for dimensions in ((0, 20), (40, 0), (-40, 20), (True, 20), (40, False),
                           (40.5, 20), (40, "20"), (None, 20), (1, 20), (1, 10000)):
            with self.subTest(dimensions=dimensions):
                with self.assertRaises(ValueError):
                    vision.output_size(*dimensions)

    def test_invalid_dimensions_never_load_model(self):
        with patch.object(vision, "load_model") as model:
            with self.assertRaises(ValueError):
                vision.detect_and_track(Path("synthetic.mp4"), {"width": 0, "height": 20},
                                        Path("synthetic.pth"), "synthetic", device="cpu")
            model.assert_not_called()

    def test_invalid_direct_decoder_rates_never_start_subprocess(self):
        for rate in (0, -1, True, 1.5, None):
            with self.subTest(rate=rate), patch.object(
                    vision.subprocess, "Popen", side_effect=AssertionError("Invalid rate reached decoder")) as process:
                with self.assertRaises(ValueError):
                    list(vision.read_frames(Path("synthetic.mp4"), rate, 40, 20))
                process.assert_not_called()

    def test_zero_batch_is_rejected_instead_of_accumulating_whole_film(self):
        frame = np.zeros((20, 40, 3), dtype=np.uint8)
        model = Mock(side_effect=lambda tensor: torch.zeros((tensor.shape[0], 0, 9)))
        outputs = Mock(side_effect=lambda predictions, *args, **kwargs: [None] * predictions.shape[0])
        with patch.dict(sys.modules, {"yolox.utils": SimpleNamespace(postprocess=outputs)}), \
                patch.object(vision, "load_model", return_value=(model, 4, 40)), \
                patch.object(vision, "preprocess", side_effect=lambda images, size, device:
                             (torch.zeros((len(images), 3, 1, 1)), 1.0)), \
                patch.object(vision, "read_frames", return_value=iter(
                    [(index / 10, frame) for index in range(5)])):
            with self.assertRaises(ValueError):
                self.detect(batch_size=0)
        model.assert_not_called()

    def test_probability_endpoints_remain_supported(self):
        frame = np.zeros((20, 40, 3), dtype=np.uint8)
        for value in (0, 1):
            with self.subTest(value=value), \
                    patch.dict(sys.modules, {"yolox.utils": SimpleNamespace(postprocess=Mock(return_value=[None]))}), \
                    patch.object(vision, "load_model", return_value=(
                        Mock(return_value=torch.zeros((1, 0, 9))), 4, 40)), \
                    patch.object(vision, "preprocess", return_value=(torch.zeros((1, 3, 1, 1)), 1.0)), \
                    patch.object(vision, "read_frames", return_value=iter([(0.0, frame)])):
                result = self.detect(cutoffs={name: value for name in vision.CLASSES.values()}, new_track_score=value)
                self.assertEqual(result["frames"], [[0.0, []]])

    def test_valid_partial_batches_remain_bounded_and_preserve_defaults(self):
        frame = np.zeros((20, 40, 3), dtype=np.uint8)
        outputs = Mock(side_effect=lambda predictions, *args, **kwargs: [None] * predictions.shape[0])
        model = Mock(side_effect=lambda tensor: torch.zeros((tensor.shape[0], 0, 9)))
        modules = {"yolox.utils": SimpleNamespace(postprocess=outputs)}
        with patch.dict(sys.modules, modules), \
                patch.object(vision, "load_model", return_value=(model, 4, 40)), \
                patch.object(vision, "preprocess", side_effect=lambda images, size, device:
                             (torch.zeros((len(images), 3, 1, 1)), 1.0)), \
                patch.object(vision, "read_frames", return_value=iter(
                    [(index / 10, frame) for index in range(5)])):
            result = self.detect()
        self.assertEqual([call.args[0].shape[0] for call in model.call_args_list], [2, 2, 1])
        self.assertEqual(result["frames"], [[index / 10, []] for index in range(5)])
        self.assertEqual(outputs.call_args.kwargs, {"conf_thre": 0.1, "nms_thre": 0.45})
        self.assertEqual(result["frame_size"], [40, 20])

    def test_normal_resolutions_preserve_decoder_geometry(self):
        for dimensions, expected in (((1920, 1080), (1920, 1080)),
                                     ((3840, 2160), (1920, 1080)),
                                     ((1280, 720), (1280, 720))):
            with self.subTest(dimensions=dimensions):
                self.assertEqual(vision.output_size(*dimensions), expected)


if __name__ == "__main__":
    unittest.main()
