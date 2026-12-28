"""Synthetic evaluation controls without film, inference or score files."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import three_point_eval as evaluation


class ThreePointEvaluationTest(unittest.TestCase):
    def report(self, values, truths):
        shots = [{"t": float(index), "kind": "FG", "team": "Valley",
                  "made": True, "points": value} for index, value in enumerate(values)]
        labels = {"mitty": {f"{index:.1f}": value for index, value in enumerate(truths)}}
        output = io.StringIO()
        with patch.object(evaluation, "hudl_threes", return_value={
            "Valley": (0, 0), "Opponent": (0, 0)
        }), contextlib.redirect_stdout(output):
            result = evaluation.report("mitty", shots, labels)
        return result, output.getvalue()

    def test_unknown_never_earns_credit(self):
        for truth in (2, 3):
            with self.subTest(truth=truth):
                result, output = self.report([None], [truth])
                self.assertEqual(result, (0, 1))
                self.assertIn("0/1 right across all labeled shots", output)
                self.assertIn("0/1 resolved; 1 unknown", output)
                self.assertIn("resolved accuracy: unavailable", output)

    def test_known_correct_and_wrong_controls(self):
        result, output = self.report([2, 3, 2, 3], [2, 3, 3, 2])
        self.assertEqual(result, (2, 2))
        self.assertIn("resolved accuracy: 2/4 right", output)
        self.assertIn("4/4 resolved; 0 unknown", output)

    def test_mixed_denominators_are_explicit(self):
        result, output = self.report([2, None, 3], [2, 2, 2])
        self.assertEqual(result, (1, 2))
        self.assertIn("1/3 right across all labeled shots", output)
        self.assertIn("resolved accuracy: 1/2 right", output)
        self.assertIn("2/3 resolved; 1 unknown", output)

    def test_unlabeled_and_uncertain_truth_do_not_enter_accuracy(self):
        result, output = self.report([None, 3, 2], ["?"])
        self.assertEqual(result, (0, 0))
        self.assertIn("FG value coverage: 2/3 resolved; 1 unknown", output)
        self.assertNotIn("hand labels:", output)

    def test_null_prediction_is_diagnosed_separately_from_wrong(self):
        result, output = self.report([None], [2])
        self.assertIn("unknown:", output)
        self.assertNotIn("wrong:", output)

    def test_unsupported_prediction_is_not_a_two(self):
        for value in (0, 1, 4, "2", False):
            with self.subTest(value=value):
                result, output = self.report([value], [2])
                self.assertEqual(result, (0, 1))
                self.assertIn("1 unknown", output)

    def test_empty_input(self):
        result, output = self.report([], [])
        self.assertEqual(result, (0, 0))
        self.assertIn("FG value coverage: 0/0 resolved; 0 unknown", output)


class HudlGameScopeTest(unittest.TestCase):
    def read(self, content, game):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scores.yaml"
            path.write_text(content)
            with patch.object(evaluation, "HUDL", path):
                return evaluation.hudl_threes(game)

    def test_missing_team_cannot_read_next_game_totals(self):
        content = ("games:\n  - id: first\n    valley: {fg3: 1/2}\n"
                   "  - id: second\n    valley: {fg3: 3/4}\n    opponent: {fg3: 5/6}\n")
        with self.assertRaises(ValueError):
            self.read(content, "first")

    def test_prefix_game_id_cannot_match_different_game(self):
        content = ("games:\n  - id: first-extra\n    valley: {fg3: 1/2}\n"
                   "    opponent: {fg3: 3/4}\n")
        with self.assertRaises(ValueError):
            self.read(content, "first")

    def test_exact_game_and_teams_are_preserved(self):
        content = ("games:\n  - id: first-extra\n    valley: {fg3: 1/2}\n"
                   "    opponent: {fg3: 3/4}\n  - id: first\n"
                   "    valley: {fg3: 5/6}\n    opponent: {fg3: 7/8}\n")
        self.assertEqual(self.read(content, "first"), {"Valley": (5, 6), "Opponent": (7, 8)})

    def test_missing_game_has_explicit_rejection(self):
        with self.assertRaises(ValueError):
            self.read("games:\n  - id: other\n    valley: {fg3: 1/2}\n", "missing")


if __name__ == "__main__":
    unittest.main()
