import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import possession


def boxes(contested=False, referee=False, ball=True):
    result = [[1, 0, 0, 20, 40, 0.9, 7]]
    if contested:
        result.append([1, 0, 0, 20, 40, 0.9, 8])
    if referee:
        result.append([2, 0, 0, 20, 40, 0.9, -1])
    if ball:
        result.append([0, 8, 18, 12, 22, 0.9, -1])
    return result


class ContestedEvidenceTest(unittest.TestCase):
    def document(self, contested=(), times=None, fps=10):
        if times is None:
            times = [index / fps for index in range(11)]
        return {"fps": fps, "frames": [[time, boxes(index in contested)]
                                       for index, time in enumerate(times)]}

    def test_outside_clear_frames_cannot_dilute_an_in_window_contest(self):
        document = self.document(contested=(2,))
        self.assertEqual(possession.contested_share(document, {"t0": 0.11, "t1": 0.29}), 1.0)

    def test_outside_contested_frames_cannot_taint_a_clear_hold(self):
        document = self.document(contested=(1, 3))
        self.assertEqual(possession.contested_share(document, {"t0": 0.11, "t1": 0.29}), 0.0)

    def test_offset_observations_are_selected_by_time_not_absolute_index(self):
        document = self.document(contested=(0, 1, 2), times=[20.0, 20.1, 20.2])
        self.assertEqual(possession.contested_share(document, {"t0": 20.0, "t1": 20.2}), 1.0)

    def test_missing_observation_cannot_shift_selection_into_a_later_frame(self):
        document = self.document(contested=(3,), times=[0.0, 0.1, 0.3, 0.4])
        self.assertEqual(possession.contested_share(document, {"t0": 0.1, "t1": 0.3}), 0.0)

    def test_exact_endpoints_and_aligned_grids_keep_existing_fraction(self):
        for fps in (10, 50):
            with self.subTest(fps=fps):
                document = self.document(contested=(1, 3), fps=fps)
                self.assertEqual(possession.contested_share(
                    document, {"t0": 1 / fps, "t1": 3 / fps}), 2 / 3)
                self.assertEqual(possession.contested_share(
                    document, {"t0": 1 / fps, "t1": 1 / fps}), 1.0)

    def test_empty_reversed_and_outside_windows_have_no_contested_evidence(self):
        document = self.document(contested=tuple(range(11)))
        for start, end in ((0.11, 0.19), (0.3, 0.2), (-2, -1), (2, 3)):
            with self.subTest(start=start, end=end):
                self.assertEqual(possession.contested_share(document, {"t0": start, "t1": end}), 0.0)
        self.assertEqual(possession.contested_share({"fps": 10, "frames": []},
                                                    {"t0": 0, "t1": 1}), 0.0)

    def test_missing_ball_and_referee_filters_are_preserved_without_mutation(self):
        document = {"fps": 10, "frames": [[0.0, boxes(True)],
                                          [0.1, boxes(True, ball=False)],
                                          [0.2, boxes(True, referee=True)]]}
        before = copy.deepcopy(document)
        self.assertEqual(possession.contested_share(document, {"t0": 0, "t1": 0.2}), 0.5)
        self.assertEqual(document, before)

    def test_outside_evidence_cannot_turn_disputed_control_into_player_credit(self):
        document = self.document(contested=(112, 113, 114, 115),
                                 times=[index / 10 for index in range(121)])
        run = {"t0": 11.11, "t1": 11.89, "team": "Valley", "sure": True, "tid": 7}
        run["contested"] = possession.contested_share(document, run)
        self.assertEqual(run["contested"], 4 / 7)
        shot = {"t": 10.0, "kind": "FG", "team": "Valley", "made": False, "basket": "left"}
        event = possession.rebound_decisions_v2(document, {"shots": [shot]},
                                               (0, 12), None, [run])[0]["event"]
        self.assertEqual(event["how"], "touch")
        self.assertNotIn("track", event)


if __name__ == "__main__":
    unittest.main()
