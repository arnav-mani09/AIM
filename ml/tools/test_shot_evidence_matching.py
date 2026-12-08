"""Offline artifact joins must not transfer another shot's identity or value."""

import contextlib
import copy
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))

import insights
import player_stats
from shot_evidence import ShotEvidenceIndex


def shot(**changes):
    return {"t": 1.001, "team": "Valley", "kind": "FG", "made": True, **changes}


class ShotEvidenceMatchingTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection", "getaddrinfo"):
            guard = patch.object(socket, name, side_effect=AssertionError("No network"))
            guard.start()
            self.addCleanup(guard.stop)

    @contextlib.contextmanager
    def files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "games.yaml").write_text("games:\n- id: sample\n")
            (root / "sample.v4.json").write_text(json.dumps({"frames": [], "tracks": {}}))
            (root / "sample.v4.players-all.json").write_text("{}")
            with patch.object(player_stats, "GAMES", root / "games.yaml"), \
                    patch.object(player_stats, "JERSEYS", root), \
                    patch.object(player_stats, "jersey_groups", return_value={0: "Valley", 1: "Opponent"}), \
                    patch.object(player_stats, "ColorCheck", side_effect=AssertionError("No film")), \
                    patch.object(insights, "TRACKS", root), patch.object(insights, "JERSEYS", root):
                yield root

    def attribution(self, current, records):
        with self.files() as root:
            targets = current if isinstance(current, list) else [current]
            (root / "sample.v4.split.json").write_text(json.dumps({"shots": targets}))
            (root / "sample.v4.threes.json").write_text(json.dumps({"shots": records}))
            with patch.object(player_stats, "find_shooter", return_value=(None, "no shooter", None, None)) as find:
                results = player_stats.attribute(root / "sample.v4.json")
                if isinstance(current, list):
                    return results, [call.args[2] for call in find.call_args_list]
                result = results[0]
                return result, find.call_args.args[2]

    def loaded(self, current, records):
        with self.files() as root:
            targets = current if isinstance(current, list) else [current]
            (root / "sample.v4.threes.json").write_text(json.dumps({"shots": targets}))
            (root / "sample.v4.player_stats.json").write_text(json.dumps({"shots": records}))
            results = insights.load_game("sample")["shots"]
            return results if isinstance(current, list) else results[0]

    def test_nearby_timestamp_does_not_borrow_another_shots_value_or_gather(self):
        result, evidence = self.attribution(shot(), [shot(t=1.004, points=3, shooter_track=7)])
        self.assertIsNone(result["points_value"])
        self.assertEqual(evidence, {})

    def test_nearby_timestamp_does_not_borrow_another_players_identity(self):
        loaded = self.loaded(shot(points=2), [shot(t=1.004, player="12", confidence=0.95)])
        self.assertIsNone(loaded["player"])
        self.assertEqual(loaded["player_conf"], 0)

    def test_conflicting_shot_context_rejects_values_and_identities(self):
        for changes in ({"team": "Opponent"}, {"kind": "FT"}, {"made": False}):
            with self.subTest(changes=changes):
                result, evidence = self.attribution(shot(), [shot(points=3, shooter_track=7, **changes)])
                self.assertIsNone(result["points_value"])
                self.assertEqual(evidence, {})
                loaded = self.loaded(shot(points=2), [shot(player="12", confidence=0.95, **changes)])
                self.assertIsNone(loaded["player"])

    def test_ambiguous_same_shot_records_abstain_in_either_order(self):
        records = [shot(points=2, player="12", confidence=0.95),
                   shot(points=3, player="23", confidence=0.95)]
        for ordered in (records, list(reversed(records))):
            with self.subTest(order=ordered):
                result, evidence = self.attribution(shot(), ordered)
                self.assertIsNone(result["points_value"])
                self.assertEqual(evidence, {})
                self.assertIsNone(self.loaded(shot(points=2), ordered)["player"])

    def test_identical_duplicates_do_not_establish_unique_evidence(self):
        record = shot(points=3, player="12", confidence=0.95)
        result, evidence = self.attribution(shot(), [record, copy.deepcopy(record)])
        self.assertIsNone(result["points_value"])
        self.assertEqual(evidence, {})
        self.assertIsNone(self.loaded(shot(points=2), [record, copy.deepcopy(record)])["player"])

    def test_unique_matching_context_disambiguates_same_time_foreign_record(self):
        own = shot(points=3, player="12", confidence=0.95)
        other = shot(team="Opponent", points=2, player="23", confidence=0.95)
        for ordered in ([own, other], [other, own]):
            with self.subTest(order=ordered):
                result, evidence = self.attribution(shot(), ordered)
                self.assertEqual(result["points_value"], 3)
                self.assertEqual(evidence, own)
                self.assertEqual(self.loaded(shot(points=3), ordered)["player"], "12")

    def test_unique_matching_evidence_and_partial_legacy_metadata_are_preserved(self):
        for record in (shot(points=3, player="12", confidence=0.95),
                       {"t": 1.001, "points": 3, "player": "12", "confidence": 0.95}):
            with self.subTest(record=record):
                result, evidence = self.attribution(shot(), [record])
                self.assertEqual(result["points_value"], 3)
                self.assertEqual(evidence, record)
                self.assertEqual(self.loaded(shot(points=3), [record])["player"], "12")

    def test_exact_timestamp_survives_integer_float_json_representation(self):
        result, _ = self.attribution(shot(t=1), [shot(t=1.0, points=3)])
        self.assertEqual(result["points_value"], 3)
        self.assertEqual(self.loaded(shot(t=1, points=3), [shot(t=1.0, player="12", confidence=0.95)])["player"], "12")

    def test_no_attribution_artifact_stays_unknown(self):
        result, evidence = self.attribution(shot(), [])
        self.assertIsNone(result["points_value"])
        self.assertEqual(evidence, {})
        self.assertIsNone(self.loaded(shot(points=3), [])["player"])

    def test_invalid_timestamps_never_match_an_event(self):
        for timestamp in (None, True, "1.001", float("nan"), float("inf")):
            with self.subTest(timestamp=timestamp):
                self.assertEqual(ShotEvidenceIndex([shot(t=timestamp)], [shot(t=timestamp)]).match(shot(t=timestamp)), {})
                self.assertEqual(ShotEvidenceIndex([shot(t=timestamp)], [shot()]).match(shot()), {})

    def test_invalid_outcome_metadata_is_not_a_boolean_match(self):
        for outcome in (1, "true", None):
            with self.subTest(outcome=outcome):
                record = shot(made=outcome, points=3, player="12", confidence=0.95)
                result, evidence = self.attribution(shot(), [record])
                self.assertIsNone(result["points_value"])
                self.assertEqual(evidence, {})
                self.assertIsNone(self.loaded(shot(points=3), [record])["player"])

    def test_matching_does_not_change_the_records_or_shots(self):
        current = shot()
        records = [shot(points=3), shot(team="Opponent", points=2)]
        original = copy.deepcopy((current, records))
        index = ShotEvidenceIndex(records, [current])
        self.assertEqual(index.match(current), records[0])
        self.assertEqual((current, records), original)

    def test_rejected_identity_does_not_assign_roster_minutes_to_another_team(self):
        with self.files() as root:
            (root / "sample.v4.threes.json").write_text(json.dumps({"shots": [shot(points=2)]}))
            (root / "sample.v4.player_stats.json").write_text(json.dumps({"shots": [
                shot(team="Opponent", player="12", player_key="0#12", confidence=0.95)]}))
            (root / "sample.v4.players.json").write_text(json.dumps({
                "0#12": {"team": 0, "number": "12", "seconds": 100}}))
            self.assertEqual(insights.load_game("sample")["players_seen"], {})

    def test_partial_evidence_cannot_be_broadcast_to_multiple_targets(self):
        for changes in ({"team": "Opponent"}, {"kind": "FT"}, {"made": False}, {}):
            with self.subTest(changes=changes):
                targets = [shot(), shot(**changes)]
                record = {"t": 1.001, "points": 3, "player": "12", "confidence": 0.95}
                results, evidence = self.attribution(targets, [record])
                self.assertIsNone(results[0]["points_value"])
                self.assertEqual(evidence, [{}, {}])
                self.assertTrue(all(row["player"] is None for row in self.loaded(targets, [record])))

    def test_complete_context_selects_unique_targets_at_the_same_time(self):
        targets = [shot(), shot(team="Opponent")]
        records = [shot(points=3, player="12", confidence=0.95),
                   shot(team="Opponent", points=2, player="23", confidence=0.95)]
        for ordered in (records, list(reversed(records))):
            with self.subTest(order=ordered):
                results, evidence = self.attribution(targets, ordered)
                self.assertEqual([row["points_value"] for row in results], [3, 2])
                self.assertEqual(evidence, records)
                self.assertEqual([row["player"] for row in self.loaded(targets, ordered)], ["12", "23"])

    def test_missing_legacy_team_uses_validated_target_for_roster_minutes(self):
        with self.files() as root:
            (root / "sample.v4.threes.json").write_text(json.dumps({"shots": [shot(points=2)]}))
            (root / "sample.v4.player_stats.json").write_text(json.dumps({"shots": [
                {"t": 1.001, "player": "12", "player_key": "0#12", "confidence": 0.95}]}))
            (root / "sample.v4.players.json").write_text(json.dumps({
                "0#12": {"team": 0, "number": "12", "seconds": 100}}))
            loaded = insights.load_game("sample")
            self.assertEqual(loaded["players_seen"], {("Valley", "12"): 100})
            self.assertEqual(loaded["shots"][0]["player"], "12")

    def test_contradictory_group_team_evidence_abstains_in_either_order(self):
        records = [shot(points=2, player="12", player_key="0#12", confidence=0.95),
                   shot(t=2, team="Opponent", points=3, player="23", player_key="0#23", confidence=0.95)]
        for ordered in (records, list(reversed(records))):
            with self.subTest(order=ordered), self.files() as root:
                (root / "sample.v4.threes.json").write_text(json.dumps({"shots": records}))
                (root / "sample.v4.player_stats.json").write_text(json.dumps({"shots": ordered}))
                (root / "sample.v4.players.json").write_text(json.dumps({
                    "0#12": {"team": 0, "number": "12", "seconds": 100}}))
                self.assertEqual(insights.load_game("sample")["players_seen"], {})

    def test_clean_package_import_and_direct_script_execution(self):
        root = Path(__file__).resolve().parents[2]
        commands = [
            [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(root)!r}); import ml.tools.insights"],
            [sys.executable, str(root / "ml/tools/insights.py"), "--help"],
        ]
        for command in commands:
            with self.subTest(command=command):
                result = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
