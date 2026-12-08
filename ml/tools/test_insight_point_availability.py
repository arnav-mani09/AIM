"""Synthetic offline availability regressions; no fixtures, inference or video."""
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
import insights as I


def shot(value=None, made=True, team="Valley", player="7", **context):
    return {"t": 1.0, "team": team, "kind": "FG", "made": made,
            "value": value, "value_known": value is not None,
            "pts": value if made else 0, "zone": "unknown", "player": player, **context}


def game(shots, poss=None):
    return {"shots": shots, "poss": poss, "players_seen": {}}


class PointAvailabilityTest(unittest.TestCase):
    def setUp(self):
        self.network = patch.object(socket, "socket", side_effect=AssertionError("network forbidden"))
        self.network.start()
        self.addCleanup(self.network.stop)

    def test_loader_preserves_null_value_and_unknown_zone(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = {"kind": "FG", "team": "Valley", "t": 1, "made": True,
                   "points": None, "feet": [130, 205], "rim_at_take": [100, 100, 120, 110],
                   "margin": -10, "basket": "left"}
            (root / "sample.v4.threes.json").write_text(json.dumps({"shots": [raw], "arcs": {
                "left": {"ellipse_rim_widths": [1, 5, 7, 2.2, 0]}}}))
            with patch.object(I, "TRACKS", root), patch.object(I, "JERSEYS", root):
                loaded = I.load_game("sample")["shots"][0]
            self.assertIsNone(loaded["value"])
            self.assertIsNone(loaded["pts"])
            self.assertFalse(loaded["value_known"])
            self.assertEqual(loaded["zone"], "unknown")

    def test_unknown_make_does_not_enter_two_point_split(self):
        counts = I.count_shots([shot(2, value_known=False, pts=2, zone="paint")])
        self.assertEqual(counts["fg2a"], 0)
        self.assertEqual(counts["fgm"], 1)
        self.assertEqual(counts["fga_value_unknown"], 1)
        self.assertEqual(counts["fgm_value_unknown"], 1)
        self.assertEqual(counts["z_paint_a"], 0)
        self.assertEqual(counts["z_unknown_a"], 1)
        self.assertIsNone(I.exact_points(counts))

    def test_unknown_make_nulls_exact_points_and_rates(self):
        report = I.build([I.game_counts(game([shot(3), shot()]))])
        team = report["teams"]["Valley"]
        self.assertIsNone(team["pts"]["value"])
        self.assertEqual(team["pts"]["known_subtotal"], 3)
        for key in ("efg_pct", "ts_pct", "fg3a_rate"):
            self.assertIsNone(team[key]["value"])
        player = report["players"]["Valley"]["7"]
        self.assertIsNone(player["pts"])
        self.assertEqual(player["pts_known"], 3)
        self.assertIsNone(player["fg3a"])

    def test_unknown_miss_preserves_exact_points_and_efg_not_attempt_split(self):
        team = I.build([I.game_counts(game([shot(3), shot(made=False)]))])["teams"]["Valley"]
        self.assertEqual(team["pts"]["value"], 3)
        self.assertEqual(team["efg_pct"]["value"], 75.0)
        self.assertEqual(team["ts_pct"]["value"], 75.0)
        self.assertIsNone(team["fg3a_rate"]["value"])
        self.assertIsNone(team["fg2"]["value"])
        self.assertEqual(team["fg3"]["known_subtotal"], "1/1")

    def test_scoped_points_and_opponent_rates(self):
        possession = {"timeline": [[0, 10, "Valley"], [10, 20, "Opponent"]], "events": [], "counts": {}}
        shots = [shot(2, second_chance=True), shot(second_chance=True, off_to=True),
                 shot(3, team="Opponent", timing="early", into_poss_s=2)]
        teams = I.build([I.game_counts(game(shots, possession))])["teams"]
        self.assertIsNone(teams["Valley"]["pts_second_chance"]["value"])
        self.assertEqual(teams["Valley"]["pts_second_chance"]["known_subtotal"], 2)
        self.assertIsNone(teams["Valley"]["pts_off_to"]["value"])
        self.assertEqual(teams["Valley"]["pts_transition"]["value"], 0)
        self.assertIsNone(teams["Valley"]["points_by_zone"]["unknown"]["value"])
        self.assertIsNone(teams["Valley"]["off_ppp"]["value"])
        self.assertEqual(teams["Valley"]["def_ppp"]["value"], 3.0)
        self.assertIsNone(teams["Opponent"]["def_ppp"]["value"])

    def test_output_does_not_claim_unmeasured_accuracy(self):
        report = I.build([I.game_counts(game([shot(3)]))])
        text = I.scouting_text(report, "Valley", "Synthetic")
        self.assertNotIn("mostly right", text)
        self.assertIn("not independently verified", text)
        self.assertNotIn("close to Hudl", " ".join(report["trust_levels"].values()))

    def test_scouting_does_not_turn_unavailable_into_zero(self):
        doc = I.build([I.game_counts(game([shot(), shot(player=None)]))])
        text = I.scouting_text(doc, "Valley", "Synthetic")
        self.assertIn("known subtotal", text)
        self.assertIn("unavailable", text)
        self.assertNotIn("0% of their shots are 3s", text)
        self.assertNotIn("None", text)

    def test_empty_all_misses_and_free_throws_are_not_unavailable_points(self):
        ft = {**shot(), "kind": "FT", "value": 1, "pts": 1}
        for shots, expected in (([], 0), ([shot(made=False)], 0), ([ft], 1)):
            with self.subTest(shots=shots):
                team = I.build([I.game_counts(game(shots))])["teams"]["Valley"]
                self.assertEqual(team["pts"]["value"], expected)
                self.assertEqual(team["pts"]["known_subtotal"], expected)
                if not shots or shots == [ft]:
                    self.assertIsNone(team["efg_pct"]["value"])
        team = I.build([I.game_counts(game([shot(made=False)]))])["teams"]["Valley"]
        self.assertEqual(team["efg_pct"]["value"], 0)
        self.assertEqual(team["ts_pct"]["value"], 0)

    def test_exhaustive_two_shot_reconciliation_and_rollup(self):
        options = list(itertools.product((None, 2, 3), (False, True)))
        for first, second in itertools.product(options, repeat=2):
            with self.subTest(first=first, second=second):
                shots = [shot(*first), shot(*second)]
                counts = I.count_shots(shots)
                self.assertEqual(counts["fga"], counts["fg2a"] + counts["fg3a"] + counts["fga_value_unknown"])
                self.assertEqual(counts["fgm"], counts["fg2m"] + counts["fg3m"] + counts["fgm_value_unknown"])
                together = I.build([I.game_counts(game(shots))])
                separate = I.build([I.game_counts(game([s])) for s in shots])
                team = together["teams"]["Valley"]
                rolled = separate["teams"]["Valley"]
                for key in ("pts", "efg_pct", "ts_pct", "fg3a_rate", "fg2", "fg3"):
                    self.assertEqual(team[key], rolled[key])
                subtotal = sum(value * made for value, made in (first, second) if value is not None)
                self.assertEqual(team["pts"]["known_subtotal"], subtotal)
                self.assertEqual(team["pts"]["value"], None if any(
                    value is None and made for value, made in (first, second)) else subtotal)

    def test_point_contexts_are_independent_and_preserve_branching(self):
        for unknown_made in (False, True):
            shots = [shot(3, timing="early", into_poss_s=2),
                     shot(made=unknown_made, timing="early", into_poss_s=2, off_to=True)]
            counts = I.count_shots(shots)
            self.assertEqual(I.exact_points(counts, "pts_transition"), None if unknown_made else 3)
            self.assertEqual(I.exact_points(counts, "pts_off_to"), None if unknown_made else 0)
            self.assertEqual(I.exact_points(counts, "pts_second_chance"), 0)
        counts = I.count_shots([shot(second_chance=True, timing="early", into_poss_s=2)])
        self.assertEqual(I.exact_points(counts, "pts_transition"), 0)

    def test_team_and_player_availability_are_local(self):
        shots = [shot(), shot(2, player="9"), shot(3, team="Opponent")]
        doc = I.build([I.game_counts(game(shots))])
        self.assertIsNone(doc["teams"]["Valley"]["pts"]["value"])
        self.assertEqual(doc["teams"]["Opponent"]["pts"]["value"], 3)
        self.assertEqual(doc["players"]["Valley"]["9"]["pts"], 2)
        self.assertIsNone(doc["players"]["Valley"]["7"]["pts"])

    def test_unsupported_values_fail_instead_of_guessing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for value in (0, 1, 4, "3", False):
                with self.subTest(value=value):
                    raw = {"kind": "FG", "team": "Valley", "made": True, "t": 1, "points": value}
                    (root / "sample.v4.threes.json").write_text(json.dumps({"shots": [raw]}))
                    with patch.object(I, "TRACKS", root), patch.object(I, "JERSEYS", root):
                        with self.assertRaises(ValueError):
                            I.load_game("sample")
                    with self.assertRaises(ValueError):
                        I.count_shots([shot(value)])

    def test_missing_value_no_margin_known_value_and_filtering(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = {"kind": "FG", "team": "Valley", "t": 1, "made": False}
            raw = [base, {**base, "t": 2, "points": 3, "made": True},
                   {**base, "t": 3, "kind": "FT", "made": True},
                   {**base, "t": 4, "kind": "warmup"}, {**base, "t": 5, "team": "other"}]
            (root / "sample.v4.threes.json").write_text(json.dumps({"shots": raw}))
            with patch.object(I, "TRACKS", root), patch.object(I, "JERSEYS", root):
                shots = I.load_game("sample")["shots"]
            self.assertEqual(len(shots), 3)
            self.assertIsNone(shots[0]["value"])
            self.assertEqual(shots[0]["pts"], 0)
            self.assertTrue(shots[1]["value_known"])
            self.assertEqual(shots[1]["value"], 3)
            self.assertEqual(shots[1]["zone"], "unknown")
            self.assertEqual(shots[2]["pts"], 1)

    def test_hudl_comparison_uses_same_availability_rules(self):
        known = I.game_counts(game([shot(3)]))
        unknown = I.game_counts(game([shot(3), shot()]))
        with patch.object(I, "hudl_totals", return_value=known["teams"]):
            rows = I.hudl_compare("synthetic", unknown)
        aim = {label: value for team, label, value, _ in rows if team == "Valley"}
        for key in ("PTS", "eFG%", "TS%", "3PA rate"):
            self.assertIsNone(aim[key])
        self.assertEqual(aim["PTS known subtotal"], 3)
        self.assertEqual(aim["FG"], "2/2")
        self.assertIn("known subtotal", aim["2PT"])
        with contextlib.redirect_stdout(io.StringIO()) as output:
            I.print_rows("synthetic", rows)
        self.assertIn("unavailable", output.getvalue())
        self.assertNotIn("None", output.getvalue())

    def test_cli_game_and_scout_write_local_json_and_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = {"shots": [{"kind": "FG", "team": "Valley", "t": 1, "made": True, "points": None}]}
            (root / "sample.v4.threes.json").write_text(json.dumps(raw))
            with patch.object(I, "TRACKS", root), patch.object(I, "JERSEYS", root), \
                    patch.object(I, "ROOT", root), patch.object(I, "OUT", root / "out"), \
                    patch.object(I, "hudl_totals", return_value=None), contextlib.redirect_stdout(io.StringIO()):
                I.main(["game", "sample", "--hudl"])
                I.main(["scout", "--team", "Valley", "--games", "sample"])
            for path in (root / "out").glob("*.json"):
                doc = json.loads(path.read_text())
                self.assertIsNone(doc["teams"]["Valley"]["pts"]["value"])
                self.assertEqual(doc["teams"]["Valley"]["pts"]["known_subtotal"], 0)
            self.assertTrue((root / "out" / "sample.insights.json").exists())
            text = (root / "out" / "valley-sample.scout.txt").read_text()
            self.assertIn("known subtotal", text)
            self.assertNotIn("None", text)


if __name__ == "__main__":
    unittest.main()
