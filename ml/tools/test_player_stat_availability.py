"""Synthetic CPU-only player arithmetic regressions; no footage or live inputs."""

import contextlib
import io
import itertools
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))


def forbid_network(*args, **kwargs):
    raise AssertionError("Network is forbidden in player availability tests")


with patch.object(socket, "socket", forbid_network):
    import insights
    import player_stats


def attributed(value, made=True, player="12", kind="FG", pts=None):
    return {"team": "Valley", "player": player, "kind": kind, "made": made,
            "points_value": value, "pts": pts if pts is not None else value if made else 0}


class PlayerStatAvailabilityTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection", "getaddrinfo"):
            guard = patch.object(socket, name, forbid_network)
            guard.start()
            self.addCleanup(guard.stop)

    @contextlib.contextmanager
    def inputs(self, shots, threes):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tracks = root / "sample.v4.json"
            tracks.write_text(json.dumps({"frames": [], "tracks": {}}))
            (root / "games.yaml").write_text("games:\n- id: sample\n")
            (root / "sample.v4.players-all.json").write_text("{}")
            (root / "sample.v4.split.json").write_text(json.dumps({"shots": shots}))
            if threes is not None:
                (root / "sample.v4.threes.json").write_text(json.dumps({"shots": threes}))
            with patch.object(player_stats, "GAMES", root / "games.yaml"), \
                    patch.object(player_stats, "JERSEYS", root), \
                    patch.object(player_stats, "jersey_groups", return_value={0: "Valley"}), \
                    patch.object(player_stats, "find_shooter", return_value=(None, "no shooter", None, None)), \
                    patch.object(player_stats, "ColorCheck", side_effect=AssertionError("No video")), \
                    patch.object(player_stats, "crops", side_effect=AssertionError("No crops")):
                yield tracks

    def test_attribution_does_not_invent_two_for_missing_or_null_fg(self):
        for threes in (None, [], [{"t": 1, "points": None}], [{"t": 1}]):
            for made in (True, False):
                with self.subTest(threes=threes, made=made):
                    with self.inputs([{"t": 1, "team": "Valley", "kind": "FG", "made": made}], threes) as tracks:
                        result = player_stats.attribute(tracks)[0]
                    self.assertIsNone(result["points_value"])
                    self.assertEqual(result["pts"], None if made else 0)

    def test_invalid_field_goal_values_fail_closed(self):
        for value in (0, 1, 4, "3"):
            with self.subTest(value=value):
                with self.inputs([{"t": 1, "team": "Valley", "kind": "FG", "made": True}],
                                 [{"t": 1, "points": value}]) as tracks:
                    with self.assertRaises(ValueError):
                        player_stats.attribute(tracks)
                with self.assertRaises(ValueError):
                    player_stats.box_score([attributed(value)])

    def test_unknown_make_is_not_an_exact_subtotal(self):
        row = player_stats.box_score([attributed(3), attributed(None, pts=2)])["Valley", "12"]
        self.assertIsNone(row["pts"])
        self.assertEqual(row["pts_known"], 3)
        self.assertEqual(row["fga_value_unknown"], 1)
        self.assertEqual(row["fgm_value_unknown"], 1)
        self.assertIsNone(row["fg3a"])
        self.assertIsNone(row["fg3m"])
        self.assertEqual(row["fg3a_known"], 1)
        self.assertEqual(row["fg3m_known"], 1)

    def test_unknown_miss_preserves_exact_points_and_made_threes(self):
        row = player_stats.box_score([attributed(3), attributed(None, made=False)])["Valley", "12"]
        self.assertEqual(row["pts"], 3)
        self.assertEqual(row["fg3m"], 1)
        self.assertIsNone(row["fg3a"])
        self.assertEqual(row["fga_value_unknown"], 1)
        self.assertEqual(row["fgm_value_unknown"], 0)

    def test_identity_and_point_availability_are_independent(self):
        rows = player_stats.box_score([attributed(3, player=None), attributed(None, pts=2)])
        self.assertEqual(rows["Valley", "unknown"]["pts"], 3)
        self.assertIsNone(rows["Valley", "12"]["pts"])
        self.assertEqual(rows["Valley", "12"]["fga"], 1)

    def test_counts_not_stale_pts_determine_points(self):
        rows = player_stats.box_score([attributed(3, pts=2), attributed(2, False, pts=3),
                                       attributed(None, kind="FT", pts=0)])
        self.assertEqual(rows["Valley", "12"]["pts"], 4)

    def test_known_values_and_free_throws_preserve_legacy_arithmetic(self):
        for kind, value in (("FG", 2), ("FG", 3), ("FT", 1)):
            for made in (True, False):
                with self.subTest(kind=kind, value=value, made=made):
                    with self.inputs([{"t": 1, "team": "Valley", "kind": kind, "made": made}],
                                     [{"t": 1, "points": value}]) as tracks:
                        result = player_stats.attribute(tracks)
                    self.assertEqual(result[0]["points_value"], value)
                    self.assertEqual(result[0]["pts"], value if made else 0)
                    row = player_stats.box_score(result)["Valley", "unknown"]
                    self.assertEqual(row["pts"], value if made else 0)
                    self.assertNotIn("pts_known", row)
                    self.assertNotIn("fga_value_unknown", row)

    def test_missing_value_and_null_pts_are_safe_in_box_score(self):
        record = attributed(None)
        del record["points_value"]
        row = player_stats.box_score([record])["Valley", "12"]
        self.assertIsNone(row["pts"])
        self.assertEqual(row["pts_known"], 0)

    def test_unknown_misses_only_have_exact_zero_points(self):
        row = player_stats.box_score([attributed(None, made=False)])["Valley", "12"]
        self.assertEqual(row["pts"], 0)
        self.assertEqual(row["pts_known"], 0)
        self.assertEqual(row["fg3m"], 0)
        self.assertIsNone(row["fg3a"])

    def test_unknown_values_do_not_contaminate_other_players_or_teams(self):
        other_team = {**attributed(3), "team": "Opponent"}
        rows = player_stats.box_score([attributed(None), attributed(2, player="23"), other_team])
        self.assertIsNone(rows["Valley", "12"]["pts"])
        self.assertEqual(rows["Valley", "23"]["pts"], 2)
        self.assertEqual(rows["Opponent", "12"]["pts"], 3)

    def test_conflicting_track_ownership_remains_fail_closed(self):
        with self.inputs([], None) as tracks:
            tracks.with_name("sample.v4.players-all.json").write_text(json.dumps({
                "0#12": {"team": 0, "number": "12", "tracks": [7]},
                "0#23": {"team": 0, "number": "23", "tracks": ["7"]},
            }))
            with patch.object(player_stats, "find_shooter", side_effect=AssertionError("Must fail first")):
                with self.assertRaisesRegex(ValueError, "multiple players"):
                    player_stats.attribute(tracks)

    def test_all_two_shot_combinations_match_corrected_insights(self):
        possibilities = [(value, made) for value in (2, 3, None) for made in (True, False)]
        for pair in itertools.product(possibilities, repeat=2):
            with self.subTest(pair=pair):
                attrs = [attributed(value, made) for value, made in pair]
                row = player_stats.box_score(attrs)["Valley", "12"]
                counts = insights.count_shots([
                    {"kind": "FG", "value": value, "value_known": value is not None,
                     "made": made} for value, made in pair])
                expected = insights.player_report(counts, 2)
                for key in ("fga", "fgm", "pts", "fg3a", "fg3m"):
                    self.assertEqual(row[key], expected[key])

    def test_cli_serializes_unavailable_values_without_exact_zero(self):
        shots = [{"t": 1, "team": "Valley", "kind": "FG", "made": True}]
        with self.inputs(shots, None) as tracks:
            stdout = io.StringIO()
            with patch.object(sys, "argv", ["player_stats.py", str(tracks)]), contextlib.redirect_stdout(stdout):
                player_stats.main()
            doc = json.loads(tracks.with_name("sample.v4.player_stats.json").read_text())
        row = doc["box_score"][0]
        self.assertEqual(row["number"], "unknown")
        self.assertIsNone(row["pts"])
        self.assertEqual(row["pts_known"], 0)
        self.assertIsNone(row["fg3a"])
        self.assertIsNone(row["fg3m"])
        self.assertIn("unavailable", stdout.getvalue())

    def test_empty_input_has_no_invented_players(self):
        self.assertEqual(dict(player_stats.box_score([])), {})


if __name__ == "__main__":
    unittest.main()
