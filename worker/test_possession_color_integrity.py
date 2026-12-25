"""Synthetic holder-color boundary checks; no film files or model inference."""

import copy
import unittest
from unittest import mock

import cv2
import numpy as np

from worker.test_possession_events import INFO, PE, fake_game


COLOR_FIELDS = {"lab", "dark", "stripes", "pix", "floor"}
NAMES = {0: "Valley", 1: "Opponent"}
RAW_EVENTS = [
    {"type": "to", "team": "Valley", "t": 1.0},
    {"type": "stl", "team": "Opponent", "t": 1.0},
    {"type": "ast", "team": "Valley", "t": 1.0},
]


def colors():
    return {"lab": [200.0, 128.0, 128.0], "dark": 0.0, "stripes": 0.0,
            "pix": [[200, 128, 128]], "floor": [150, 128, 128]}


class PossessionColorIntegrityTest(unittest.TestCase):
    def build_stubbed(self, runs, reader, video="synthetic.mp4"):
        with mock.patch.object(PE.P, "hold_runs", return_value=runs), \
                mock.patch.object(PE.P, "read_holder_colors", side_effect=reader) as read, \
                mock.patch.object(PE.P, "run_v2", return_value=([{"team": "Valley"}], RAW_EVENTS)) as rules:
            result = PE.build_possession({}, [], INFO, (0, 2), None, NAMES,
                                         video, log=lambda message: None)
        return result, rules.call_args.args[-1], read

    def assert_fallback(self, result, runs):
        self.assertFalse(result["info"]["film_read"])
        self.assertTrue(result["info"]["film_error"])
        for run in runs:
            self.assertFalse(COLOR_FIELDS.intersection(run))
        if not runs:
            self.assertEqual(result["events"], [])
            self.assertEqual(result["info"]["play_coverage"],
                             {"rebounds": "unavailable", "turnovers": "unavailable"})
            return
        self.assertEqual([event["confidence"] for event in result["events"]],
                         [0.42, 0.35, 0.28])
        self.assertEqual([event["parts"]["event"] for event in result["events"]],
                         [0.42, 0.35, 0.28])
        self.assertTrue(all(not event["detail"]["film_read"] for event in result["events"]))
        self.assertEqual([event["hidden"] for event in result["events"]], [False, True, True])

    def test_partial_actual_reader_failed_frame_and_empty_crop_fall_back(self):
        for failure in ("frame", "crop"):
            with self.subTest(failure=failure):
                doc = {"frame_size": [20, 20], "frames": [[0.0], [1.0]]}
                runs = [{"k": index, "box": [0, 0, 20, 20]} for index in range(2)]
                if failure == "crop":
                    runs[1]["box"] = [-20, 0, 0, 20]
                image = np.full((20, 20, 3), 180, dtype=np.uint8)
                capture = mock.MagicMock()
                capture.isOpened.return_value = True
                timestamps = iter((0.0, 1000.0))
                capture.get.side_effect = lambda field: 10.0 if field == cv2.CAP_PROP_FPS else next(timestamps)
                capture.set.return_value = True
                capture.grab.return_value = True
                capture.read.side_effect = [(True, image),
                                            (False, None) if failure == "frame" else (True, image)]
                with mock.patch.object(cv2, "VideoCapture", return_value=capture), \
                        mock.patch.object(PE.P, "hold_runs", return_value=runs), \
                        mock.patch.object(PE.P, "run_v2", return_value=([{"team": "Valley"}], RAW_EVENTS)) as rules:
                    result = PE.build_possession(doc, [], INFO, (0, 2), None, NAMES,
                                                 "synthetic.mp4", log=lambda message: None)
                self.assert_fallback(result, rules.call_args.args[-1])
                capture.release.assert_called_once()

    def test_actual_reader_clock_mismatch_uses_tracker_fallback(self):
        doc = {"frame_size": [20, 20], "frames": [[1.0]]}
        runs = [{"k": 0, "box": [0, 0, 20, 20]}]
        capture = mock.MagicMock()
        capture.isOpened.return_value = True
        capture.get.side_effect = lambda field: 10.0 if field == cv2.CAP_PROP_FPS else 100.0
        capture.set.return_value = True
        capture.grab.return_value = True
        capture.read.return_value = True, np.full((20, 20, 3), 180, dtype=np.uint8)
        with mock.patch.object(cv2, "VideoCapture", return_value=capture), \
                mock.patch.object(PE.P, "hold_runs", return_value=runs), \
                mock.patch.object(PE.P, "run_v2", return_value=([{"team": "Valley"}], RAW_EVENTS)) as rules:
            result = PE.build_possession(doc, [], INFO, (0, 2), None, NAMES,
                                         "synthetic.mp4", log=lambda message: None)
        self.assert_fallback(result, rules.call_args.args[-1])
        self.assertIn("RuntimeError", result["info"]["film_error"])
        capture.release.assert_called_once()

    def test_invalid_payloads_cannot_claim_film_success_or_reach_rules(self):
        invalid = [
            {"pix": []},
            {"pix": [[200, 128, 128]]},
            {**colors(), "pix": []},
            {**colors(), "pix": [[200, 128]]},
            {**colors(), "pix": [[float("nan"), 128, 128]]},
            {**colors(), "pix": [[256, 128, 128]]},
            {**colors(), "lab": [200, float("inf"), 128]},
            {**colors(), "dark": -0.1},
            {**colors(), "stripes": float("nan")},
            {**colors(), "floor": [150, 128]},
        ]
        for payload in invalid:
            with self.subTest(payload=payload):
                def reader(doc, runs, video):
                    runs[0].update(copy.deepcopy(payload))

                result, runs, _ = self.build_stubbed([{"tid": 1}], reader)
                self.assert_fallback(result, runs)

    def test_noop_and_empty_holds_do_not_claim_success(self):
        for runs in ([], [{"tid": 1}]):
            with self.subTest(runs=runs):
                result, passed, _ = self.build_stubbed(runs, lambda *args: None)
                self.assert_fallback(result, passed)

    def test_no_video_does_not_call_reader(self):
        result, runs, read = self.build_stubbed([{"tid": 1}], None, video=None)
        read.assert_not_called()
        self.assert_fallback(result, runs)
        self.assertEqual(result["info"]["film_error"], "no film")

    def test_exception_after_success_discards_the_whole_pass(self):
        def reader(doc, runs, video):
            runs[0].update(colors())
            raise RuntimeError("synthetic private payload")

        result, runs, _ = self.build_stubbed([{"tid": 1}, {"tid": 2}], reader)
        self.assert_fallback(result, runs)
        self.assertEqual(result["info"]["film_error"], "can't read film (RuntimeError)")
        self.assertNotIn("private", str(result))

    def test_lab_only_and_partial_reads_match_real_tracker_fallback(self):
        doc = fake_game()
        baseline = PE.build_possession(doc, [], INFO, (0, 59.9), None, NAMES,
                                       log=lambda message: None)

        def lab_only(doc, runs, video):
            for run in runs:
                run.update(lab=[200, 128, 128], dark=0.5, stripes=10.0)

        def partial(doc, runs, video):
            self.assertGreater(len(runs), 1)
            runs[0].update(colors())

        for reader in (lab_only, partial):
            with self.subTest(reader=reader.__name__):
                with mock.patch.object(PE.P, "read_holder_colors", side_effect=reader):
                    result = PE.build_possession(doc, [], INFO, (0, 59.9), None, NAMES,
                                                 "synthetic.mp4", log=lambda message: None)
                self.assertTrue(baseline["events"])
                self.assertEqual(result["events"], baseline["events"])
                self.assertFalse(result["info"]["film_read"])

    def test_complete_valid_pass_preserves_confidence_and_hidden_types(self):
        def reader(doc, runs, video):
            for run in runs:
                run.update(colors())

        result, runs, _ = self.build_stubbed([{"tid": 1}, {"tid": 2}], reader)
        self.assertTrue(result["info"]["film_read"])
        self.assertIsNone(result["info"]["film_error"])
        self.assertEqual([run["pix"] for run in runs], [colors()["pix"], colors()["pix"]])
        self.assertEqual([event["confidence"] for event in result["events"]], [0.6, 0.5, 0.4])
        self.assertEqual([event["hidden"] for event in result["events"]], [False, True, True])

    def test_floor_is_optional_in_actual_reader_contract(self):
        def reader(doc, runs, video):
            runs[0].update(colors())
            runs[0].pop("floor")

        result, _, _ = self.build_stubbed([{"tid": 1}], reader)
        self.assertTrue(result["info"]["film_read"])


if __name__ == "__main__":
    unittest.main()
