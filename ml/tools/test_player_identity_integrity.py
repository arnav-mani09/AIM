"""Synthetic CPU-only identity tests; network access is forbidden while running."""

import copy
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch


def forbid_network(*args, **kwargs):
    raise AssertionError("Network access is forbidden in identity integrity tests")


with patch.object(socket, "socket", forbid_network), \
        patch.object(socket, "create_connection", forbid_network), \
        patch.object(socket, "getaddrinfo", forbid_network):
    import player_stats


class PlayerIdentityIntegrityTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection", "getaddrinfo"):
            target = socket
            guard = patch.object(target, name, forbid_network)
            guard.start()
            self.addCleanup(guard.stop)
        self.players = {
            "0#12": {"team": 0, "number": "12", "tracks": [7, "8"]},
            "0#23": {"team": 0, "number": "23", "tracks": [9]},
            "1#12": {"team": 1, "number": "12", "tracks": [10]},
        }

    def test_conflicting_track_owners_are_rejected_in_both_orders(self):
        self.players["0#23"]["tracks"].append("7")
        for players in (self.players, dict(reversed(list(self.players.items())))):
            with self.subTest(order=list(players)):
                with self.assertRaisesRegex(ValueError, "7"):
                    player_stats.player_index(players)

    def test_cross_team_track_conflict_is_rejected(self):
        self.players["1#12"]["tracks"].append(7)
        with self.assertRaisesRegex(ValueError, "7"):
            player_stats.player_index(self.players)

    def test_valid_index_preserves_mixed_track_types_and_same_number_across_teams(self):
        self.assertEqual(player_stats.player_index(self.players),
                         {"7": "0#12", "8": "0#12", "9": "0#23", "10": "1#12"})

    def test_repeated_track_within_one_player_is_idempotent(self):
        self.players["0#12"]["tracks"].extend([7, "7"])
        self.assertEqual(player_stats.player_index(self.players)["7"], "0#12")

    def test_empty_index_is_preserved(self):
        self.assertEqual(player_stats.player_index({}), {})

    def test_success_and_failure_do_not_mutate_players(self):
        for conflict in (False, True):
            with self.subTest(conflict=conflict):
                players = copy.deepcopy(self.players)
                if conflict:
                    players["0#23"]["tracks"].append(7)
                before = copy.deepcopy(players)
                if conflict:
                    with self.assertRaises(ValueError):
                        player_stats.player_index(players)
                else:
                    player_stats.player_index(players)
                self.assertEqual(players, before)

    def test_independent_calls_do_not_retain_track_ownership(self):
        first = player_stats.player_index(self.players)
        second = player_stats.player_index({"1#4": {"tracks": [7]}})
        self.assertEqual(first["7"], "0#12")
        self.assertEqual(second, {"7": "1#4"})
        with self.assertRaises(ValueError):
            player_stats.player_index({"0#12": {"tracks": [7]}, "1#4": {"tracks": ["7"]}})
        self.assertEqual(player_stats.player_index(self.players), first)

    def test_valid_order_does_not_change_index(self):
        self.assertEqual(player_stats.player_index(self.players),
                         player_stats.player_index(dict(reversed(list(self.players.items())))))

    def attribute(self, players):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tracks = root / "synthetic.v4.json"
            tracks.write_text(json.dumps({"frames": [], "tracks": {}}))
            (root / "games.yaml").write_text("games:\n  - id: synthetic\n")
            (root / "synthetic.v4.split.json").write_text(json.dumps({"shots": [
                {"t": 5.0, "team": "Valley", "kind": "FG", "made": True}]}))
            (root / "synthetic.v4.threes.json").write_text(json.dumps({"shots": [
                {"t": 5.0, "team": "Valley", "kind": "FG", "made": True, "points": 2}]}))
            (root / "synthetic.v4.players-all.json").write_text(json.dumps(players))
            with patch.object(player_stats, "GAMES", root / "games.yaml"), \
                    patch.object(player_stats, "JERSEYS", root), \
                    patch.object(player_stats, "jersey_groups", return_value={0: "Valley", 1: "Opponent"}), \
                    patch.object(player_stats, "ColorCheck", side_effect=AssertionError("No film decoding")), \
                    patch.object(player_stats, "find_shooter", return_value=(
                        "7", "gather", 4.0, [1, 0, 0, 20, 100, 0.9, 7])) as shooter:
                result = player_stats.attribute(tracks)
                return result, shooter.call_count

    def test_valid_attribution_and_box_score_are_preserved(self):
        result, calls = self.attribute(self.players)
        self.assertEqual(calls, 1)
        self.assertEqual(result, [{
            "t": 5.0, "team": "Valley", "kind": "FG", "made": True,
            "points_value": 2, "pts": 2, "shooter_track": "7", "shooter_from": "gather",
            "player": "12", "player_key": "0#12", "step": "own number", "confidence": 0.85,
            "box": [0, 0, 20, 100], "box_t": 4.0,
        }])
        self.assertEqual(dict(player_stats.box_score(result)), {
            ("Valley", "12"): {"fga": 1, "fgm": 1, "pts": 2},
        })

    def test_conflicting_attribution_is_rejected_instead_of_high_confidence_name(self):
        self.players["0#23"]["tracks"].append(7)
        with self.assertRaisesRegex(ValueError, "7"):
            self.attribute(self.players)

    def test_missing_player_mapping_preserves_unknown_attribution(self):
        result, calls = self.attribute({})
        self.assertEqual(calls, 1)
        self.assertIsNone(result[0]["player"])
        self.assertIsNone(result[0]["player_key"])
        self.assertEqual(result[0]["step"], "unknown")
        self.assertEqual(result[0]["confidence"], 0.0)
        self.assertEqual(dict(player_stats.box_score(result)), {
            ("Valley", "unknown"): {"fga": 1, "fgm": 1, "pts": 2},
        })


if __name__ == "__main__":
    unittest.main()
