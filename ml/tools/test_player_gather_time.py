"""Synthetic shooter selection around timestamp zero; no film or inference."""

import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import player_stats


class GatherTimeTest(unittest.TestCase):
    def setUp(self):
        ball = [0, 8, 8, 12, 12, 0.9, -1]
        self.first_box = [1, 0, 0, 20, 20, 0.9, 7]
        self.later_box = [1, 0, 0, 20, 20, 0.9, 8]
        self.frames = [[0.0, [ball, self.first_box]], [1.0, [ball, self.later_box]]]
        self.game = SimpleNamespace(
            tracks={"7": {"group": 0}, "8": {"group": 0}},
            window=lambda start, end: [frame for frame in self.frames if start <= frame[0] <= end],
        )
        self.shot = {"kind": "FG", "t": 2.0}

    def test_zero_gather_uses_its_own_window_instead_of_later_player(self):
        for take in (0, 0.0):
            with self.subTest(take=take):
                result = player_stats.find_shooter(self.game, self.shot, {"take": take}, 0)
                self.assertEqual(result, ("7", "nearest to ball", 0.0, self.first_box))

    def test_zero_gather_uses_its_own_box_for_color_validation(self):
        shifted_box = [1, 5, 0, 25, 20, 0.9, 7]
        self.frames[1][1] = [shifted_box]
        check = SimpleNamespace(group=Mock(return_value=0))
        evidence = {"take": 0.0, "shooter_track": 7, "shooter_from": "ball at the gather"}
        result = player_stats.find_shooter(self.game, self.shot, evidence, 0, check)
        self.assertEqual(result, ("7", "gather", 0.0, self.first_box))
        check.group.assert_called_once_with(0.0, self.first_box)

    def test_positive_gather_retains_existing_selection(self):
        self.assertEqual(player_stats.find_shooter(self.game, self.shot, {"take": 1.0}, 0),
                         ("8", "nearest to ball", 1.0, self.later_box))

    def test_missing_or_null_gather_retains_shot_relative_fallback(self):
        for evidence in ({}, {"take": None}):
            with self.subTest(evidence=evidence):
                self.assertEqual(player_stats.find_shooter(self.game, self.shot, evidence, 0),
                                 ("8", "nearest to ball", 1.0, self.later_box))

    def test_free_throw_timing_is_not_changed_by_field_goal_gather(self):
        shot = {"kind": "FT", "t": 2.0}
        with patch.object(player_stats, "nearest_to_ball", return_value=["7"]) as nearby, \
                patch.object(player_stats, "track_box_near", return_value=(0.0, self.first_box)) as box:
            player_stats.find_shooter(self.game, shot, {"take": 0.0}, 0)
        nearby.assert_called_once_with(self.game, -1.5, 1.2, 0)
        self.assertAlmostEqual(box.call_args.args[2], 0.4)

    def test_selection_does_not_rewrite_inputs(self):
        evidence = {"take": 0.0}
        original = copy.deepcopy((self.frames, self.shot, evidence))
        player_stats.find_shooter(self.game, self.shot, evidence, 0)
        self.assertEqual((self.frames, self.shot, evidence), original)


if __name__ == "__main__":
    unittest.main()
