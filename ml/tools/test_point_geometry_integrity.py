"""CPU-only geometry integrity regressions and valid-input controls.

No video is opened or decoded. Run with the existing ML Python environment:
    PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -m unittest ml.tools.test_point_geometry_integrity -v
"""

import contextlib
import copy
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ml" / "tools"))
sys.path.insert(0, str(ROOT / "worker"))

import three_point as geometry  # noqa: E402
import shot_events  # noqa: E402


class SyntheticGeometryCase(unittest.TestCase):
    def setUp(self):
        self.doc = {"frame_size": [960, 600], "fps": 1, "frames": [[40.0, []]]}
        self.shot = {"kind": "FG", "t": 10.0, "team": "Valley", "made": True,
                     "rim": [490.0, 110.0, 510.0, 130.0], "shooter_track": 7}
        self.takeoff = {"take": 9.0, "feet": [440.0, 200.0],
                        "rim_at_take": self.shot["rim"],
                        "shooter_box": [430.0, 140.0, 450.0, 200.0]}
        self.arc = ((geometry.BX, geometry.BY, 40.0, 30.0, 0.0), 1.0)

    @contextlib.contextmanager
    def synthetic_frames(self, arc=None, takeoff=None):
        capture = MagicMock(spec=["isOpened", "release"])
        capture.isOpened.return_value = True
        image = np.zeros((600, 960, 3), np.uint8)
        lines = np.zeros((600, 960), np.float32)
        with patch.object(geometry.cv2, "VideoCapture", return_value=capture), \
                patch.object(geometry, "read_at", return_value=image), \
                patch.object(geometry, "line_map", return_value=lines), \
                patch.object(geometry, "find_takeoff", return_value=takeoff or self.takeoff), \
                patch.object(geometry, "fit_arc", return_value=arc or self.arc), \
                patch.object(geometry, "refine", return_value=None), \
                contextlib.redirect_stdout(io.StringIO()):
            yield capture

    def worker_result(self, shots=None):
        split_info = {"votes": {"left": 10, "right": 0}, "valley_basket_first_half": "left",
                      "warmup_dropped": 0, "dead_ball_dropped": 0}
        with patch.object(shot_events.game_window, "find_window", return_value={"found": False}), \
                patch.object(shot_events.shot_rules, "find_shots", return_value=[]), \
                patch.object(shot_events, "group_names", return_value=({}, False)), \
                patch.object(shot_events.shot_split, "split", return_value=(
                    [self.shot] if shots is None else shots, split_info)):
            return shot_events.build_events(self.doc, video="synthetic-unused", possession=False)


class ValidGeometryControls(SyntheticGeometryCase):
    def test_map_places_rim_center_and_width_and_round_trips(self):
        rim = [90.0, 40.0, 130.0, 60.0]
        before = list(rim)
        matrix = geometry.to_map(rim)
        center = np.array([110.0, 50.0, 1.0])
        np.testing.assert_allclose(matrix @ center, [geometry.RX, geometry.RY])
        np.testing.assert_allclose(matrix @ [130.0, 50.0, 1.0]
                                   - matrix @ [90.0, 50.0, 1.0], [geometry.SC, 0])
        inverse = geometry.cv2.invertAffineTransform(matrix)
        np.testing.assert_allclose(inverse @ [*(matrix @ center), 1.0], center[:2])
        self.assertEqual(rim, before)

    def test_rescaled_image_and_rim_preserve_map_coordinates(self):
        point = np.array([440.0, 200.0, 1.0])
        original = geometry.to_map(self.shot["rim"]) @ point
        for factor in (0.5, 2.0, 4.0):
            with self.subTest(factor=factor):
                rim = [value * factor for value in self.shot["rim"]]
                scaled = geometry.to_map(rim) @ [point[0] * factor, point[1] * factor, 1.0]
                np.testing.assert_allclose(scaled, original)

    def test_rotated_ellipse_radius_satisfies_ellipse_equation(self):
        angle = np.deg2rad(27.0)
        arc = ((geometry.BX, geometry.BY, 120.0, 50.0, angle), 1.0)
        rotation = np.array([[np.cos(angle), np.sin(angle)], [-np.sin(angle), np.cos(angle)]])
        for degrees in (-170.0, -45.0, 0.0, 35.0, 90.0, 179.0):
            with self.subTest(degrees=degrees):
                radius = geometry.arc_radius(arc, degrees)
                ray = np.array([np.cos(np.deg2rad(degrees)), np.sin(np.deg2rad(degrees))])
                local = rotation @ (radius * ray)
                self.assertAlmostEqual((local[0] / 120.0) ** 2 + (local[1] / 50.0) ** 2, 1.0)

    def test_real_classifier_preserves_existing_point_threshold(self):
        for feet_x, expected in ((464.0, 2), (460.0, 2), (456.0, 3)):
            with self.subTest(feet_x=feet_x):
                shot = copy.deepcopy(self.shot)
                takeoff = {**self.takeoff, "feet": [feet_x, 200.0]}
                with self.synthetic_frames(takeoff=takeoff):
                    geometry.classify(self.doc, [shot], "synthetic-unused")
                self.assertEqual(shot["points"], expected)
                expected_margin = geometry.ARC_FT * (abs(feet_x - geometry.BX) / 40.0 - 1)
                self.assertEqual(shot["margin"], round(expected_margin, 1))

    def test_worker_publishes_valid_synthetic_geometry_without_mutating_split_input(self):
        before = copy.deepcopy(self.shot)
        with self.synthetic_frames():
            result = self.worker_result()
        event = result["events"][0]
        self.assertEqual(event["shot_type"], "fg3")
        self.assertEqual(event["detail"]["margin"], 9.9)
        self.assertEqual(event["parts"]["shot_type"], 0.85)
        self.assertEqual(result["box_score"]["valley"]["pts"], 3)
        self.assertEqual(self.shot, before)


class ShooterMaskBoundsTest(unittest.TestCase):
    def test_fully_offscreen_boxes_leave_visible_lines_unchanged(self):
        lines = np.ones((60, 96), np.float32)
        for box in ([-40, 10, -10, 40], [106, 10, 136, 40],
                    [10, -40, 40, -10], [10, 70, 40, 100]):
            with self.subTest(box=box):
                np.testing.assert_array_equal(geometry.blank_box(lines, box), lines)
        np.testing.assert_array_equal(lines, np.ones_like(lines))

    def test_offscreen_mask_preserves_real_refinement_evidence(self):
        lines = np.zeros((600, 960), np.float32)
        lines[geometry.BY, 449:452] = 1
        matrix = np.float32([[1, 0, 0], [0, 1, 0]])
        radius = geometry.refine(lines, matrix, 180.0, 40.0)
        self.assertEqual(radius, 50.0)
        masked = geometry.blank_box(lines, [-40, 140, -10, 210])
        self.assertEqual(geometry.refine(masked, matrix, 180.0, 40.0), radius)

    def test_visible_masks_preserve_padding_and_do_not_mutate_input(self):
        lines = np.ones((60, 96), np.float32)
        for box, rows, columns in (([20, 10, 40, 30], slice(10, 32), slice(17, 44)),
                                   ([-10, -10, 10, 10], slice(0, 12), slice(0, 14)),
                                   ([86, 50, 106, 70], slice(50, 60), slice(83, 96))):
            with self.subTest(box=box):
                expected = lines.copy()
                expected[rows, columns] = 0
                np.testing.assert_array_equal(geometry.blank_box(lines, box), expected)
        np.testing.assert_array_equal(lines, np.ones_like(lines))


class CaptureLifecycleTest(SyntheticGeometryCase):
    def test_successful_classification_releases_capture(self):
        shot = copy.deepcopy(self.shot)
        with self.synthetic_frames() as capture:
            arcs = geometry.classify(self.doc, [shot], "synthetic-unused")
            capture.release.assert_called_once_with()
        self.assertTrue(arcs)
        self.assertEqual(shot["points"], 3)

    def test_empty_and_unreadable_frame_runs_release_capture(self):
        for shots in ([], [copy.deepcopy(self.shot)]):
            with self.subTest(shots=bool(shots)), self.synthetic_frames() as capture, \
                    patch.object(geometry, "read_at", return_value=None):
                self.assertEqual(geometry.classify(self.doc, shots, "synthetic-unused"), {})
                capture.release.assert_called_once_with()

    def test_failed_open_releases_capture_before_raising(self):
        with self.synthetic_frames() as capture:
            capture.isOpened.return_value = False
            with self.assertRaises(OSError):
                geometry.classify(self.doc, [copy.deepcopy(self.shot)], "synthetic-unused")
            capture.release.assert_called_once_with()

    def test_read_and_fit_exceptions_release_capture_without_changing_error(self):
        for stage in ("read_at", "fit_arc"):
            with self.subTest(stage=stage), self.synthetic_frames() as capture, \
                    patch.object(geometry, stage, side_effect=RuntimeError("synthetic analysis failure")):
                with self.assertRaisesRegex(RuntimeError, "synthetic analysis failure"):
                    geometry.classify(self.doc, [copy.deepcopy(self.shot)], "synthetic-unused")
                capture.release.assert_called_once_with()

    def test_worker_rollback_preserves_input_and_releases_capture(self):
        before = copy.deepcopy(self.shot)
        with self.synthetic_frames() as capture, \
                patch.object(geometry, "fit_arc", side_effect=RuntimeError("synthetic fit failure")):
            result = self.worker_result()
            capture.release.assert_called_once_with()
        self.assertEqual(result["three_point"], "failed: RuntimeError")
        self.assertEqual(result["events"][0]["shot_type"], "fg_unknown")
        self.assertEqual(self.shot, before)


class GeometryIntegrityContracts(SyntheticGeometryCase):
    """Unsupported geometry must not establish a point-value call."""

    def test_invalid_transform_does_not_discard_other_shot_classifications(self):
        for rim in ([490.0, 110.0, 510.0, 110.0], [510.0, 110.0, 490.0, 130.0],
                    [490.0, 110.0, float("nan"), 130.0]):
            for invalid_first in (False, True):
                with self.subTest(rim=rim, invalid_first=invalid_first):
                    valid = copy.deepcopy(self.shot)
                    invalid = {**self.shot, "t": 20.0}
                    shots = [invalid, valid] if invalid_first else [valid, invalid]
                    before = copy.deepcopy(shots)
                    invalid_takeoff = {**self.takeoff, "rim_at_take": rim}
                    takeoffs = ([invalid_takeoff, self.takeoff] if invalid_first
                                else [self.takeoff, invalid_takeoff])
                    with self.synthetic_frames(), patch.object(
                            geometry, "find_takeoff", side_effect=takeoffs):
                        result = self.worker_result(shots)
                    self.assertTrue(result["three_point"].startswith("ran:"))
                    events = {event["t"]: event for event in result["events"]}
                    self.assertEqual(events[10.0]["shot_type"], "fg3")
                    self.assertEqual(events[10.0]["parts"]["shot_type"], 0.85)
                    self.assertEqual(events[20.0]["shot_type"], "fg_unknown")
                    self.assertEqual(events[20.0]["parts"]["shot_type"], 0.5)
                    self.assertEqual(events[20.0]["detail"]["arc_source"], "invalid rim")
                    for key in ("court_x", "court_y", "zone", "margin"):
                        self.assertIsNone(events[20.0]["detail"][key])
                    self.assertEqual(shots, before)

    def test_other_invalid_rim_geometry_is_rejected(self):
        for rim in ([10.0, 20.0, 10.0, 40.0], [10.0, 40.0, 30.0, 20.0],
                    [0.0, 0.0, 1e-300, 1.0]):
            with self.subTest(rim=rim), self.assertRaises(ValueError):
                geometry.to_map(rim)

    def test_invalid_ellipse_parameters_and_unsupported_contrast_are_unknown(self):
        for parameters, contrast in (((geometry.BX, geometry.BY, -1.0, 30.0, 0.0), 1.0),
                                     ((geometry.BX, geometry.BY, 40.0, float("inf"), 0.0), 1.0),
                                     ((geometry.BX, geometry.BY, 1e300, 1e300, 0.0), 1.0),
                                     (self.arc[0], float("nan")), (self.arc[0], -1.0)):
            with self.subTest(parameters=parameters, contrast=contrast):
                self.assertIsNone(geometry.arc_radius((parameters, contrast), 0.0))

    def test_zero_length_outward_ray_does_not_support_a_point_call(self):
        arc = ((geometry.BX - 40.0, geometry.BY, 40.0, 30.0, 0.0), 1.0)
        self.assertIsNone(geometry.arc_radius(arc, 0.0))

    def test_positive_contrast_preserves_supported_geometry_without_new_cutoff(self):
        self.assertAlmostEqual(geometry.arc_radius((self.arc[0], 1e-12), 0.0), 40.0)

    def test_missing_and_invalid_arc_clear_prior_classification_geometry(self):
        for takeoff in (None, self.takeoff):
            with self.subTest(takeoff=takeoff):
                shot = {**self.shot, "points": 3, "margin": 9.0, "court_x": 10.0,
                        "court_y": 20.0, "zone": "left wing", "line_at": [1, 2]}
                with self.synthetic_frames(arc=(self.arc[0], 0.0)), \
                        patch.object(geometry, "find_takeoff", return_value=takeoff):
                    geometry.classify(self.doc, [shot], "synthetic-unused")
                for key in ("points", "margin", "court_x", "court_y", "zone", "line_at"):
                    self.assertIsNone(shot[key], key)

    def test_observed_no_takeoff_heuristic_remains_unchanged(self):
        for path, expected in (([(9.0, 500.0, 150.0)], 2), ([(9.0, 200.0, 50.0)], 3)):
            with self.subTest(path=path), patch.object(geometry, "ball_path", return_value=path):
                self.assertEqual(geometry.no_takeoff_points(self.doc, self.shot), expected)

    def test_nonfinite_and_nonnumeric_margin_never_establish_confidence(self):
        for margin in (float("inf"), float("-inf"), "3", True):
            with self.subTest(margin=margin):
                self.assertIsNone(shot_events.shot_type_confidence(
                    {"points": 3, "margin": margin, "arc_source": "own frame"}))

    def test_nan_rim_is_rejected_before_affine_transform(self):
        with self.assertRaises(ValueError):
            geometry.to_map([10.0, 20.0, float("nan"), 40.0])

    def test_infinite_rim_is_rejected_before_affine_transform(self):
        with np.errstate(invalid="ignore"), self.assertRaises(ValueError):
            geometry.to_map([10.0, 20.0, float("inf"), 40.0])

    def test_reversed_rim_width_is_rejected(self):
        with self.assertRaises(ValueError):
            geometry.to_map([30.0, 20.0, 10.0, 40.0])

    def test_zero_rim_height_is_rejected(self):
        with self.assertRaises(ValueError):
            geometry.to_map([10.0, 20.0, 30.0, 20.0])

    def test_zero_ellipse_axis_does_not_return_nan_radius(self):
        arc = ((geometry.BX, geometry.BY, 0.0, 100.0, 0.0), 1.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            try:
                radius = geometry.arc_radius(arc, 0.0)
            except ValueError:
                return
        self.assertIsNone(radius)

    def test_nonfinite_ellipse_angle_does_not_return_nan_radius(self):
        arc = ((geometry.BX, geometry.BY, 100.0, 100.0, float("nan")), 1.0)
        try:
            radius = geometry.arc_radius(arc, 0.0)
        except ValueError:
            return
        self.assertIsNone(radius)

    def test_invalid_fit_is_not_published_as_behind_basket_geometry(self):
        arc = ((geometry.BX + 200.0, geometry.BY, 40.0, 30.0, 0.0), 1.0)
        self.assertIsNone(geometry.arc_radius(arc, 0.0))
        before = copy.deepcopy(self.shot)
        with self.synthetic_frames(arc=arc):
            result = self.worker_result()
        self.assertEqual(self.shot, before)
        event = result["events"][0]
        self.assertIsNone(event["detail"]["court_x"])
        self.assertIsNone(event["detail"]["court_y"])
        self.assertIsNone(event["detail"]["zone"])

    def test_zero_contrast_fit_is_not_published_as_supported_geometry(self):
        with self.synthetic_frames(arc=(self.arc[0], 0.0)):
            result = self.worker_result()
        event = result["events"][0]
        self.assertIsNone(event["detail"]["court_x"])
        self.assertIsNone(event["detail"]["court_y"])
        self.assertIsNone(event["detail"]["zone"])

    def test_empty_ball_path_does_not_establish_three_points(self):
        self.assertEqual(geometry.ball_path(self.doc, self.shot["t"]), [])
        self.assertIsNone(geometry.no_takeoff_points(self.doc, self.shot))

    def test_nonfinite_margin_does_not_establish_high_confidence(self):
        confidence = shot_events.shot_type_confidence(
            {"points": 3, "margin": float("nan"), "arc_source": "own frame"})
        self.assertIsNone(confidence)


if __name__ == "__main__":
    unittest.main()
