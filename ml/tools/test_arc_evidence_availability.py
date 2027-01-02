"""Missing court-line support is unavailable geometry, not a batch failure."""

import copy
import unittest
from unittest.mock import patch

import numpy as np

from ml.tools.test_point_geometry_integrity import SyntheticGeometryCase, geometry


class ArcEvidenceAvailabilityTest(SyntheticGeometryCase):
    def test_empty_covered_response_is_unavailable(self):
        for cover in (np.zeros((geometry.MAP_H, geometry.MAP_W), dtype=bool),
                      np.ones((geometry.MAP_H, geometry.MAP_W), dtype=bool)):
            with self.subTest(covered=int(cover.sum())):
                response = np.zeros(cover.shape, np.float32)
                before = response.copy()
                self.assertIsNone(geometry.fit_arc(response, cover, 'left'))
                np.testing.assert_array_equal(response, before)

    def test_response_only_outside_coverage_is_not_evidence(self):
        response = np.zeros((geometry.MAP_H, geometry.MAP_W), np.float32)
        response[300, 500] = 1
        cover = np.ones(response.shape, bool)
        cover[300, 500] = False
        self.assertIsNone(geometry.fit_arc(response, cover, 'right'))

    def test_marks_above_floor_are_not_arc_evidence(self):
        response = np.zeros((geometry.MAP_H, geometry.MAP_W), np.float32)
        response[:geometry.RY] = 1
        self.assertIsNone(geometry.fit_arc(response, np.ones(response.shape, bool), 'left'))

    def test_absent_arc_has_no_radius(self):
        self.assertIsNone(geometry.arc_radius(None, 0))

    def test_nonfinite_floor_response_is_unavailable(self):
        for value in (float('nan'), float('inf')):
            with self.subTest(value=value):
                response = np.zeros((geometry.MAP_H, geometry.MAP_W), np.float32)
                response[300, 500] = value
                self.assertIsNone(geometry.fit_arc(response, np.ones(response.shape, bool), 'left'))

    def test_positive_response_without_a_covered_ellipse_is_unavailable(self):
        response = np.zeros((geometry.MAP_H, geometry.MAP_W), np.float32)
        response[300, 500] = 1
        cover = response > 0
        grid = [np.zeros(1)] * 5
        with patch.object(geometry.np, 'meshgrid', return_value=grid):
            self.assertIsNone(geometry.fit_arc(response, cover, 'left'))

    def test_supported_synthetic_ellipse_retains_positive_fit(self):
        response = np.zeros((geometry.MAP_H, geometry.MAP_W), np.float32)
        geometry.cv2.ellipse(response, (geometry.BX, geometry.BY), (160, 80), 0, 0, 360, 1, 2)
        grid = [np.array([value]) for value in (geometry.BX, geometry.BY, 160, 80, 0)]
        with patch.object(geometry.np, 'meshgrid', return_value=grid):
            arc = geometry.fit_arc(response, np.ones(response.shape, bool), 'left')
        self.assertIsNotNone(arc)
        self.assertGreater(arc[1], 0)
        self.assertIsNotNone(geometry.arc_radius(arc, 0))

    def test_no_arc_keeps_fg_unknown_without_batch_failure(self):
        with self.synthetic_frames() as capture, patch.object(geometry, 'fit_arc', return_value=None):
            result = self.worker_result()
        capture.release.assert_called_once_with()
        self.assertTrue(result['three_point'].startswith('ran:'))
        shot = result['events'][0]
        self.assertEqual(shot['shot_type'], 'fg_unknown')
        self.assertEqual(shot['detail']['arc_source'], 'unavailable arc')
        self.assertIsNone(shot['detail']['margin'])
        self.assertIsNone(shot['detail']['court_x'])
        self.assertIsNone(shot['detail']['court_y'])
        self.assertIsNone(shot['detail']['zone'])
        self.assertIsNone(result['box_score']['valley']['pts'])

    def test_actual_fitter_handles_single_takeoff_without_four_frame_coverage(self):
        fit_arc = geometry.fit_arc
        with self.synthetic_frames(), patch.object(geometry, 'fit_arc', side_effect=fit_arc):
            result = self.worker_result()
        self.assertTrue(result['three_point'].startswith('ran:'))
        event = result['events'][0]
        self.assertEqual(event['shot_type'], 'fg_unknown')
        self.assertEqual(event['detail']['arc_source'], 'unavailable arc')
        self.assertIsNotNone(event['detail']['take'])

    def test_missing_one_basket_arc_preserves_other_basket_classification(self):
        second = {**copy.deepcopy(self.shot), 't': 20.0, 'rim': [100.0, 110.0, 120.0, 130.0]}
        takeoffs = [self.takeoff, {**self.takeoff, 'rim_at_take': second['rim']}]
        originals = [copy.deepcopy(self.shot), copy.deepcopy(second)]
        with self.synthetic_frames(), \
                patch.object(geometry, 'find_takeoff', side_effect=takeoffs), \
                patch.object(geometry, 'fit_arc', side_effect=lambda response, cover, side, **kwargs:
                             self.arc if side == 'right' else None):
            result = self.worker_result([self.shot, second])
        self.assertTrue(result['three_point'].startswith('ran:'))
        events = {event['t']: event for event in result['events']}
        self.assertEqual(events[10.0]['shot_type'], 'fg3')
        self.assertEqual(events[20.0]['shot_type'], 'fg_unknown')
        self.assertEqual(events[20.0]['detail']['arc_source'], 'unavailable arc')
        self.assertEqual([self.shot, second], originals)

    def test_missing_arc_does_not_drop_free_throw(self):
        free_throw = {**self.shot, 'kind': 'FT', 't': 20.0}
        with self.synthetic_frames(), patch.object(geometry, 'fit_arc', return_value=None):
            result = self.worker_result([self.shot, free_throw])
        self.assertTrue(result['three_point'].startswith('ran:'))
        self.assertEqual([event['shot_type'] for event in result['events']], ['fg_unknown', 'ft'])
        self.assertEqual(result['box_score']['valley']['ftm'], 1)

    def test_unsupported_mirrored_refit_preserves_existing_supported_arc(self):
        second = {**copy.deepcopy(self.shot), 't': 20.0, 'rim': [100.0, 110.0, 120.0, 130.0]}
        takeoffs = [self.takeoff, {**self.takeoff, 'rim_at_take': second['rim']}]
        with self.synthetic_frames(), \
                patch.object(geometry, 'find_takeoff', side_effect=takeoffs), \
                patch.object(geometry, 'fit_arc', side_effect=[self.arc, (self.arc[0], 0.1), None]):
            result = self.worker_result([self.shot, second])
        self.assertTrue(result['three_point'].startswith('ran:'))
        self.assertEqual([event['shot_type'] for event in result['events']], ['fg3', 'fg3'])

    def test_supported_mirrored_refit_can_recover_initially_unavailable_arc(self):
        second = {**copy.deepcopy(self.shot), 't': 20.0, 'rim': [100.0, 110.0, 120.0, 130.0]}
        takeoffs = [self.takeoff, {**self.takeoff, 'rim_at_take': second['rim']}]
        with self.synthetic_frames(), \
                patch.object(geometry, 'find_takeoff', side_effect=takeoffs), \
                patch.object(geometry, 'fit_arc', side_effect=[self.arc, None, self.arc]) as fitting:
            result = self.worker_result([self.shot, second])
        self.assertEqual(fitting.call_count, 3)
        self.assertIn('around', fitting.call_args.kwargs)
        self.assertTrue(result['three_point'].startswith('ran:'))
        self.assertEqual([event['shot_type'] for event in result['events']], ['fg3', 'fg3'])


if __name__ == '__main__':
    unittest.main()
