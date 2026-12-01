"""Synthetic tests call real installed/worker transforms, without loading weights."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import preprocess_parity_eval as parity


class ProtocolTests(unittest.TestCase):
    def test_synthetic_existing_output_refused_before_dependencies(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(parity, "dependencies") as deps:
            with self.assertRaises(FileExistsError):
                parity.run_synthetic(Path(folder))
            deps.assert_not_called()

    def test_cli_refuses_legacy_inference_entrypoints(self):
        for arguments in ([], ["--child"]):
            with self.subTest(arguments=arguments), patch("sys.argv", ["audit", *arguments]), \
                    patch.object(parity, "run") as run, patch("sys.stderr"):
                with self.assertRaises(SystemExit) as raised:
                    parity.main()
                self.assertEqual(raised.exception.code, 2)
                run.assert_not_called()

    def test_predetermined_selection_ignores_input_order(self):
        images = [{"id": image_id} for image_id in reversed(parity.EXPECTED_IDS + [999])]
        self.assertEqual([image["id"] for image in parity.select_images({"images": images})],
                         parity.EXPECTED_IDS)

    def test_changed_membership_rejected(self):
        with self.assertRaises(ValueError):
            parity.select_images({"images": [{"id": 1}]})

    def test_existing_output_refused_before_inference(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(parity, "freeze") as freeze:
            with self.assertRaises(FileExistsError):
                parity.run(Path(folder))
            freeze.assert_not_called()

    def test_input_mutation_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "input"
            path.write_bytes(b"abc")
            record = parity.file_record(path)
            path.write_bytes(b"abd")
            with self.assertRaises(ValueError):
                parity.verify_record(record)

    def test_same_class_pairing_and_zero_boxes(self):
        reference = [{"image_id": 802, "category_id": 0, "score": 0.6, "bbox": [1, 2, 3, 4]}]
        worker = [{**reference[0], "score": 0.7}, {**reference[0], "category_id": 1}]
        result = parity.compare_predictions(reference, worker)
        self.assertEqual(len(result["pairs"]), 1)
        self.assertAlmostEqual(result["pairs"][0]["score_delta"], 0.1)
        self.assertEqual(len(result["worker_only"]), 1)
        self.assertEqual(parity.compare_predictions([], []),
                         {"pairs": [], "worker_only": [], "reference_only": []})

    def test_baseline_score_cutoffs_restore_without_clipping(self):
        rows = [[-1, 2, 5, 10, 1, 0.2, 0], [0, 0, 1, 1, 1, 0.19, 0],
                [0, 0, 1, 1, 1, 0.49, 3]]
        predictions = parity.predictions_from_rows(rows, 802, 0.5)
        self.assertEqual(len(predictions), 1)
        self.assertEqual(predictions[0]["bbox"], [-2, 4, 12, 16])


class ActualTransformTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cv2, cls.np, cls.torch, _, _, cls.vision, cls.augment = parity.dependencies()

    def transformed(self, frame, size):
        return parity.tensor_evidence(frame, size, self.vision, self.augment)

    def test_bgr_chw_scale_top_left_padding(self):
        frame = self.np.full((5, 9, 3), [11, 83, 241], dtype=self.np.uint8)
        reference, worker, evidence = self.transformed(frame, 13)
        for array in (reference, worker):
            self.assertEqual(array.shape, (3, 13, 13))
            self.assertEqual(array.dtype, self.np.float32)
            self.np.testing.assert_allclose(array[:, :7, :],
                                           self.np.broadcast_to(self.np.array([11, 83, 241])[:, None, None],
                                                                (3, 7, 13)), atol=0.0001)
            self.np.testing.assert_array_equal(array[:, 7:, :], 114)
        self.assertEqual(evidence["resized_hw"], [7, 13])
        self.assertTrue(evidence["pad_exact_114_both"])
        self.assertEqual(evidence["ratio"], 13 / 9)

    def test_odd_landscape_portrait_square_up_down_and_identity(self):
        generator = self.np.random.default_rng(123)
        for height, width, size in [(7, 11, 16), (11, 7, 16), (17, 29, 8),
                                    (29, 17, 8), (13, 13, 8), (8, 8, 8)]:
            with self.subTest(shape=(height, width), size=size):
                frame = generator.integers(0, 256, (height, width, 3), dtype=self.np.uint8)
                reference, worker, evidence = self.transformed(frame, size)
                expected, ratio = self.augment.preproc(frame, (size, size))
                self.np.testing.assert_array_equal(reference, expected)
                self.assertEqual(evidence["ratio"], ratio)
                target = (int(height * ratio), int(width * ratio))
                expected_worker = self.torch.nn.functional.interpolate(
                    self.torch.from_numpy(frame).permute(2, 0, 1)[None].float(),
                    size=target, mode="bilinear", align_corners=False)[0].numpy()
                self.np.testing.assert_array_equal(worker[:, :target[0], :target[1]], expected_worker)
                self.assertTrue(evidence["pad_exact_114_both"])
                if (height, width) == (8, 8):
                    self.np.testing.assert_array_equal(reference, worker)

    def test_quantization_difference_on_exact_half_resize(self):
        frame = self.np.zeros((4, 4, 3), dtype=self.np.uint8)
        frame[::2, ::2] = 1
        reference, worker, evidence = self.transformed(frame, 2)
        self.np.testing.assert_array_equal(reference, 0)
        self.np.testing.assert_array_equal(worker, 0.25)
        self.assertEqual(evidence["full"]["max_abs"], 0.25)
        self.assertEqual(evidence["full"]["changed"], 12)

    def test_reference_uint8_resize_vs_float_resize(self):
        frame = self.np.random.default_rng(5).integers(0, 256, (17, 29, 3), dtype=self.np.uint8)
        reference, worker, evidence = self.transformed(frame, 13)
        height, width = evidence["resized_hw"]
        resized = self.cv2.resize(frame, (width, height), interpolation=self.cv2.INTER_LINEAR)
        self.np.testing.assert_array_equal(reference[:, :height, :width], resized.transpose(2, 0, 1))
        self.assertTrue(self.np.all(reference == self.np.floor(reference)))
        self.assertTrue(self.np.any(worker != self.np.floor(worker)))
        self.assertGreater(evidence["resized"]["changed"], 0)
        self.assertNotEqual(evidence["sha256"]["reference"], evidence["sha256"]["worker"])

    def test_legacy_is_not_the_reference_contract(self):
        frame = self.np.full((4, 4, 3), [10, 50, 200], dtype=self.np.uint8)
        reference, worker, _ = self.transformed(frame, 4)
        legacy, _ = self.augment.ValTransform(legacy=True)(frame, None, (4, 4))
        self.np.testing.assert_array_equal(reference, worker)
        self.assertFalse(self.np.array_equal(reference, legacy))
        self.np.testing.assert_array_equal(reference[:, 0, 0], [10, 50, 200])

    def test_batch_actual_worker_matches_single_frames(self):
        frames = [self.np.full((7, 11, 3), value, dtype=self.np.uint8) for value in (20, 200)]
        batch, ratio = self.vision.preprocess(frames, 16, "cpu")
        self.assertEqual(ratio, 16 / 11)
        for index, frame in enumerate(frames):
            single, _ = self.vision.preprocess([frame], 16, "cpu")
            self.torch.testing.assert_close(batch[index], single[0], rtol=0, atol=0)

    def test_extreme_zero_resized_dimension_rejected_by_both(self):
        frame = self.np.zeros((1, 100, 3), dtype=self.np.uint8)
        with self.assertRaises(self.cv2.error):
            self.augment.ValTransform(legacy=False)(frame, None, (8, 8))
        with self.assertRaises(RuntimeError):
            self.vision.preprocess([frame], 8, "cpu")

    def test_shape_and_nonfinite_comparisons_rejected(self):
        with self.assertRaises(ValueError):
            parity.difference(self.np.zeros((1,)), self.np.zeros((2,)))
        with self.assertRaises(ValueError):
            parity.difference(self.np.array([self.np.nan]), self.np.zeros((1,)))

    def test_channels_stay_distinct_and_input_is_not_mutated(self):
        frame = self.np.zeros((11, 7, 3), dtype=self.np.uint8)
        frame[:, :, 0] = self.np.arange(11, dtype=self.np.uint8)[:, None]
        frame[:, :, 1] = 83
        frame[:, :, 2] = 241
        original = frame.copy()
        reference, worker, evidence = self.transformed(frame, 16)
        self.np.testing.assert_array_equal(frame, original)
        height, width = evidence["resized_hw"]
        for array in (reference, worker):
            self.assertTrue(array.flags.c_contiguous)
            self.np.testing.assert_allclose(array[1, :height, :width], 83, atol=0.0001)
            self.np.testing.assert_allclose(array[2, :height, :width], 241, atol=0.0001)
            self.assertLess(float(array[0, :height, :width].max()), 11)
            self.np.testing.assert_array_equal(array[:, :, width:], 114)

    def test_synthetic_cases_repeat_exactly_without_model_loading(self):
        first, second = parity.synthetic_cases(self.np), parity.synthetic_cases(self.np)
        self.assertEqual(len(first), 9)
        for (name, frame, size), (other_name, other_frame, other_size) in zip(first, second):
            self.assertEqual((name, size), (other_name, other_size))
            self.np.testing.assert_array_equal(frame, other_frame)


if __name__ == "__main__":
    unittest.main()
