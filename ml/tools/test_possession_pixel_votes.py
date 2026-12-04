import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import possession


class PixelVoteEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.refs = {"Valley": [180, 100, 128], "Opponent": [180, 156, 128]}

    def vote(self, pixels, refs=None, **fields):
        run = {"pix": pixels, **fields}
        possession.pixel_votes([run], self.refs if refs is None else refs)
        return run["vote"], run["px"]

    def test_identical_team_references_do_not_make_every_pixel_valley(self):
        refs = {"Valley": [180, 100, 128], "Opponent": [180, 100, 128]}
        self.assertEqual(self.vote([[180, 100, 128]] * 4, refs), (0.0, 0.0))

    def test_team_midpoint_abstains_instead_of_favoring_first_class(self):
        self.assertEqual(self.vote([[180, 128, 128]] * 4), (0.0, 0.0))
        swapped = {"Valley": self.refs["Opponent"], "Opponent": self.refs["Valley"]}
        self.assertEqual(self.vote([[180, 128, 128]] * 4, swapped), (0.0, 0.0))

    def test_shadow_tie_is_not_team_evidence(self):
        refs = {"Valley": [40, 128, 128], "Opponent": [180, 156, 128]}
        self.assertEqual(self.vote([[40, 128, 128]], refs), (0.0, 0.0))

    def test_floor_tie_is_not_team_evidence(self):
        self.assertEqual(self.vote([self.refs["Valley"]], floor=self.refs["Valley"]),
                         (0.0, 0.0))

    def test_ties_remain_in_support_denominator_without_casting_team_votes(self):
        pixels = [self.refs["Valley"], self.refs["Valley"], self.refs["Opponent"],
                  [180, 128, 128], [40, 128, 128]]
        self.assertEqual(self.vote(pixels), (0.333, 0.6))

    def test_unique_nearest_colors_keep_existing_votes_and_support(self):
        pixels = [self.refs["Valley"], self.refs["Valley"], self.refs["Opponent"],
                  [40, 128, 128]]
        self.assertEqual(self.vote(pixels), (0.333, 0.75))
        self.assertEqual(self.vote([[180, 127.999, 128]]), (1.0, 1.0))
        self.assertEqual(self.vote([[180, 128.001, 128]]), (-1.0, 1.0))

    def test_empty_samples_are_skipped_and_inputs_are_not_rewritten(self):
        runs = [{"pix": [], "vote": 0.2}, {}, {"pix": [self.refs["Valley"]], "tid": 7}]
        before = copy.deepcopy(runs)
        refs = copy.deepcopy(self.refs)
        possession.pixel_votes(runs, refs)
        self.assertEqual(runs[:2], before[:2])
        self.assertEqual(runs[2], {**before[2], "vote": 1.0, "px": 1.0})
        self.assertEqual(refs, self.refs)

    def rebound(self, pixels):
        run = {"pix": pixels, "t0": 11.0, "t1": 11.6, "tid": 7,
               "team": "Opponent", "sure": True, "contested": 0.0}
        possession.pixel_votes([run], self.refs)
        shot = {"t": 10.0, "team": "Valley", "made": False, "kind": "FG", "basket": "left"}
        decisions = possession.rebound_decisions_v2(
            {"fps": 10, "frames": []}, {"shots": [shot]}, (0, 30), None, [run])
        return decisions[0]["event"]

    def test_ambiguous_pixel_vote_cannot_establish_observed_rebound_or_player(self):
        event = self.rebound([[180, 128, 128]] * 4)
        self.assertEqual((event["how"], event["evidence"]), ("unresolved", "control_team_unknown"))
        self.assertNotIn("track", event)

    def test_unique_pixel_vote_preserves_observed_rebound_control(self):
        event = self.rebound([self.refs["Valley"]] * 4)
        self.assertEqual((event["type"], event["how"], event["track"]), ("oreb", "control", 7))


if __name__ == "__main__":
    unittest.main()
