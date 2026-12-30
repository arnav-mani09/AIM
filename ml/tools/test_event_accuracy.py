import contextlib
import copy
import hashlib
import io
import itertools
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import event_accuracy as evaluation


class EventAccuracyTest(unittest.TestCase):
    def setUp(self):
        self.reference, self.prediction = copy.deepcopy(evaluation.example_inputs())

    def score(self, tolerance=1):
        return evaluation.evaluate(self.reference, self.prediction, tolerance)

    def test_duplicate_semantic_events_cannot_inflate_matching(self):
        for key in ("reference", "prediction"):
            with self.subTest(input=key):
                document = copy.deepcopy(getattr(self, key))
                duplicate = copy.deepcopy(document["events"][0])
                duplicate["id"] = "different-id-same-event"
                document["events"].append(duplicate)
                reference = document if key == "reference" else self.reference
                prediction = document if key == "prediction" else self.prediction
                with self.assertRaisesRegex(ValueError, "duplicate event identity"):
                    evaluation.evaluate(reference, prediction)

    def test_conflicting_shot_attributes_do_not_create_distinct_events(self):
        duplicate = copy.deepcopy(self.prediction["events"][0])
        duplicate.update(id="conflicting-outcome", made=False, shot_type="fg2")
        self.prediction["events"].append(duplicate)
        with self.assertRaisesRegex(ValueError, "duplicate event identity"):
            self.score()

    def test_opposing_teams_and_adjacent_timestamps_remain_distinct(self):
        duplicate = copy.deepcopy(self.prediction["events"][0])
        duplicate.update(id="opposing-team", team="opponent")
        self.prediction["events"].append(duplicate)
        adjacent = copy.deepcopy(self.prediction["events"][0])
        adjacent.update(id="adjacent-time", t=adjacent["t"] + 0.000001)
        self.prediction["events"].append(adjacent)
        self.assertEqual(self.score()["detection"]["predictions_in_scope"], 4)

    def test_example_separates_unknown_wrong_and_correct_player(self):
        report = self.score()
        self.assertEqual(report["detection"]["precision"], 1)
        self.assertEqual(report["detection"]["recall"], 1)
        self.assertEqual(report["detection_by_kind"]["made_fg"]["matched"], 2)
        self.assertEqual(report["detection_by_kind"]["made_fg"]["precision"], 1)
        self.assertIsNone(report["detection"]["full_game_recall"])
        self.assertEqual(report["point_value"]["prediction_unknown_rate"], 0.5)
        self.assertEqual(report["point_value"]["resolution_coverage"], 0.5)
        self.assertEqual(report["point_value"]["resolved_accuracy"], 0)
        self.assertEqual(report["player_attribution"]["coverage"], 0.5)
        self.assertEqual(report["player_attribution"]["accuracy"], 1)
        self.assertTrue(report["synthetic"])

    def test_unknown_never_correct_and_zero_denominators_are_null(self):
        for row in self.prediction["events"]:
            row.update(shot_type="fg_unknown", player_number=None)
        report = self.score()
        self.assertEqual(report["point_value"]["correct"], 0)
        self.assertIsNone(report["point_value"]["resolved_accuracy"])
        self.assertEqual(report["point_value"]["resolution_coverage"], 0)
        self.assertEqual(report["player_attribution"]["correct"], 0)
        self.assertIsNone(report["player_attribution"]["accuracy"])

    def test_unknown_truth_excluded_not_equal_to_unknown_prediction(self):
        for row in self.reference["events"]:
            row.update(shot_type="fg_unknown", player_number=None)
        report = self.score()
        self.assertEqual(report["point_value"]["unknown_truth_shots"], 2)
        self.assertEqual(report["point_value"]["correct"], 0)
        self.assertIsNone(report["point_value"]["resolution_coverage"])
        self.assertEqual(report["player_attribution"]["unknown_truth_players"], 2)
        self.assertIsNone(report["player_attribution"]["accuracy"])

    def test_equal_aggregate_points_do_not_mean_event_accuracy(self):
        self.prediction["events"][0]["shot_type"] = "fg2"
        report = self.score()
        self.assertEqual(report["point_value"]["resolved_accuracy"], 0)
        self.assertEqual(report["point_value"]["correct"], 0)

    def test_detection_misses_and_extras(self):
        self.prediction["events"][1]["t"] = 25
        report = self.score()["detection"]
        self.assertEqual((report["matched"], report["missed_labels"], report["false_positives"]), (1, 1, 1))
        self.assertEqual((report["precision"], report["recall"]), (0.5, 0.5))

    def test_nonexhaustive_reference_cannot_measure_precision_or_recall(self):
        self.reference["scope"]["exhaustive"] = False
        self.prediction["events"][1]["t"] = 25
        report = self.score()["detection"]
        self.assertIsNone(report["precision"])
        self.assertIsNone(report["recall"])
        self.assertIsNone(report["false_positives"])
        self.assertEqual(report["unjudged_predictions"], 1)
        self.assertEqual(report["label_recovery"], 0.5)

    def test_outside_scope_predictions_are_not_false_positives(self):
        self.prediction["events"][1]["t"] = 31
        report = self.score()["detection"]
        self.assertEqual(report["predictions_outside_scope"], 1)
        self.assertEqual(report["precision"], 1)
        self.assertEqual(report["recall"], 0.5)

    def test_inclusive_tolerance_and_preserved_subsecond_precision(self):
        self.reference["events"][0]["recording_second"] = 10.001
        self.prediction["events"][0]["t"] = 10.004
        self.assertEqual(self.score(0.0031)["detection"]["matched"], 1)
        self.assertEqual(self.score(0.0029)["detection"]["matched"], 0)
        self.prediction["events"][0]["t"] = 11.001
        self.assertEqual(self.score(1)["detection"]["matched"], 2)

    def test_team_outcome_and_ft_kind_are_not_interchangeable(self):
        for mutation in ({"team": "opponent"}, {"made": False}, {"shot_type": "ft"},
                         {"type": "oreb", "shot_type": "none", "made": False}):
            with self.subTest(mutation=mutation):
                reference, prediction = copy.deepcopy(evaluation.example_inputs())
                prediction["events"][0].update(mutation)
                self.assertEqual(evaluation.evaluate(reference, prediction)["detection"]["matched"], 1)

    def test_no_tolerance_bridging_disjoint_review_intervals(self):
        self.reference["scope"]["intervals"] = [[0, 10], [10.1, 30]]
        self.reference["events"][0]["recording_second"] = 10
        self.prediction["events"][0]["t"] = 10.1
        self.assertEqual(self.score()["detection"]["matched"], 1)

    def test_nearby_extra_prediction_is_one_false_positive_and_ambiguous(self):
        extra = {**self.prediction["events"][0], "id": "nearby-extra", "t": 10.5}
        self.prediction["events"].append(extra)
        report = self.score()
        self.assertEqual(report["detection"]["matched"], 2)
        self.assertEqual(report["detection"]["false_positives"], 1)
        self.assertEqual(report["ambiguity"]["truth_ids"], ["truth-1"])
        self.assertEqual(report["point_value"]["unambiguous_matched_shots"], 1)

    def test_maximum_cardinality_not_greedy_nearest(self):
        self.reference["events"][0]["recording_second"] = 10
        self.reference["events"][1]["recording_second"] = 11
        self.prediction["events"][0]["t"] = 10.5
        self.prediction["events"][1]["t"] = 9
        report = self.score(1)
        self.assertEqual(report["detection"]["matched"], 2)
        self.assertEqual(report["ambiguity"]["matched_pairs_excluded_from_attributes"], 2)
        self.assertEqual(report["point_value"]["resolved"], 0)

    def test_same_clock_events_remain_distinct_but_ambiguous(self):
        for index, row in enumerate(self.reference["events"]):
            row.update(recording_second=10 + index * 0.5, clock="13:45")
        for index, row in enumerate(self.prediction["events"]):
            row["t"] = 10.1 + index * 0.5
        report = self.score(1)
        self.assertEqual(report["detection"]["matched"], 2)
        self.assertEqual(len(report["ambiguity"]["truth_ids"]), 2)
        self.assertIsNone(report["player_attribution"]["accuracy"])

    def test_input_reordering_cannot_change_tied_matches(self):
        self.reference["events"][1]["recording_second"] = 10.5
        self.prediction["events"][1]["t"] = 10.75
        baseline = self.score()
        self.reference["events"].reverse()
        self.prediction["events"].reverse()
        self.assertEqual(self.score(), baseline)

    def test_jersey_leading_zero_is_not_same_identity(self):
        self.prediction["events"][0]["player_number"] = "0"
        self.assertEqual(self.score()["player_attribution"]["accuracy"], 0.5)
        self.prediction["events"][0]["player_number"] = "00"
        self.assertEqual(self.score()["player_attribution"]["accuracy"], 1)

    def test_raw_official_reference_and_model_assisted_labels_fail_closed(self):
        self.reference["recording_aligned"] = False
        with self.assertRaises(ValueError):
            self.score()
        self.reference["recording_aligned"] = True
        self.reference["review"]["reviewer_type"] = "model"
        with self.assertRaises(ValueError):
            self.score()
        self.reference["review"].update(reviewer_type="human", independent_of_predictions=False)
        with self.assertRaises(ValueError):
            self.score()

    def test_exact_source_key_hash_and_game_binding(self):
        for field, value in (("film_key", "synthetic/proxy.mp4"), ("recording_sha256", "f" * 64)):
            with self.subTest(field=field):
                prediction = copy.deepcopy(self.prediction)
                prediction["source"][field] = value
                with self.assertRaises(ValueError):
                    evaluation.evaluate(self.reference, prediction)
        self.prediction["game_id"] = "other"
        with self.assertRaises(ValueError):
            self.score()

    def test_worker_top_level_source_disagreement_rejected(self):
        self.prediction["film_key"] = "different.mp4"
        with self.assertRaises(ValueError):
            self.score()

    def test_missing_provenance_and_duplicate_ids_rejected(self):
        for key in ("source", "alignment", "review", "game_id", "scope"):
            with self.subTest(key=key):
                reference = copy.deepcopy(self.reference)
                del reference[key]
                with self.assertRaises(ValueError):
                    evaluation.evaluate(reference, self.prediction)
        for document in (self.reference, self.prediction):
            saved = document["events"][1]["id"]
            document["events"][1]["id"] = document["events"][0]["id"]
            with self.assertRaises(ValueError):
                self.score()
            document["events"][1]["id"] = saved

    def test_invalid_numbers_types_and_scopes(self):
        for tolerance in (True, -1, float("nan"), float("inf"), "1"):
            with self.subTest(tolerance=tolerance), self.assertRaises(ValueError):
                self.score(tolerance)
        for field, value in (("t", True), ("t", float("nan")), ("t", -1),
                             ("made", 1), ("shot_type", []), ("type", {}), ("player_number", True)):
            with self.subTest(field=field, value=value):
                prediction = copy.deepcopy(self.prediction)
                prediction["events"][0][field] = value
                with self.assertRaises(ValueError):
                    evaluation.evaluate(self.reference, prediction)
        for intervals in ([], [[20, 10]], [[0, 15], [15, 30]], [[False, 30]]):
            with self.subTest(intervals=intervals):
                reference = copy.deepcopy(self.reference)
                reference["scope"]["intervals"] = intervals
                with self.assertRaises(ValueError):
                    evaluation.evaluate(reference, self.prediction)

    def test_truth_outside_scope_and_game_clocks_without_recording_time_rejected(self):
        self.reference["events"][0]["recording_second"] = 31
        with self.assertRaises(ValueError):
            self.score()
        del self.reference["events"][0]["recording_second"]
        self.reference["events"][0]["clock"] = "19:50"
        with self.assertRaises(ValueError):
            self.score()

    def test_empty_complete_negative_and_empty_prediction_metrics(self):
        self.reference["events"] = []
        report = self.score()["detection"]
        self.assertEqual(report["false_positives"], 2)
        self.assertEqual(report["precision"], 0)
        self.assertIsNone(report["recall"])
        self.prediction["events"] = []
        report = self.score()["detection"]
        self.assertIsNone(report["precision"])
        self.assertIsNone(report["recall"])

    def test_full_game_requires_human_and_boundary_confirmation(self):
        self.reference["scope"].update(kind="full_game", completeness_evidence="all game reviewed")
        with self.assertRaises(ValueError):
            self.score()
        self.reference["scope"]["timeline_independently_confirmed"] = True
        self.assertIsNone(self.score()["detection"]["full_game_recall"])
        self.reference["review"]["reviewer_type"] = "human"
        self.assertEqual(self.score()["detection"]["full_game_recall"], 1)

    def test_nonshot_events_have_no_points_denominator(self):
        self.reference["scope"]["event_kinds"] = ["oreb"]
        for row in self.reference["events"] + self.prediction["events"]:
            row.update(type="oreb", shot_type="none", made=False)
        report = self.score()
        self.assertEqual(report["detection"]["matched"], 2)
        self.assertEqual(report["point_value"]["unambiguous_matched_shots"], 0)
        self.assertIsNone(report["point_value"]["resolved_accuracy"])

    def test_actual_worker_shaped_nonshots_and_preserved_rebound_subtype(self):
        kinds = ("oreb", "dreb", "to", "ast", "stl")
        self.reference["scope"]["event_kinds"] = list(kinds)
        self.reference["events"], self.prediction["events"] = [], []
        for index, kind in enumerate(kinds):
            worker_row = {"type": kind, "t": float(5 * index + 1), "team": "valley",
                          "shot_type": "none", "made": False, "confidence": 0.5,
                          "player_number": None, "rim": None, "hidden": kind in ("ast", "stl"),
                          "parts": {"event": 0.5}, "detail": {"film_read": False}}
            self.prediction["events"].append({**worker_row, "id": f"predicted-{index}"})
            self.reference["events"].append({**worker_row, "id": f"truth-{index}",
                                             "recording_second": worker_row["t"],
                                             "reference_id": f"source-row-{index}"})
        original = copy.deepcopy(self.prediction)
        report = self.score()
        self.assertEqual(report["detection"]["matched"], 5)
        self.assertEqual(set(report["detection_by_kind"]), set(kinds))
        self.assertEqual(self.prediction, original)
        self.prediction["events"][0]["type"] = "dreb"
        report = self.score()
        self.assertEqual(report["detection"]["matched"], 4)
        self.assertEqual(report["detection"]["false_positives"], 1)
        self.assertEqual(report["detection"]["missed_labels"], 1)

    def test_worker_integer_jersey_matches_decimal_without_losing_truth_zeroes(self):
        self.reference["events"][0]["player_number"] = "23"
        self.prediction["events"][0].update(player_number=23, confidence=0.9,
                                             point_value_source="model", parts={}, detail={})
        original = copy.deepcopy(self.prediction)
        self.assertEqual(self.score()["player_attribution"]["accuracy"], 1)
        self.assertEqual(self.prediction, original)
        self.reference["events"][0]["player_number"] = "00"
        self.prediction["events"][0]["player_number"] = 0
        self.assertEqual(self.score()["player_attribution"]["accuracy"], 0.5)
        self.reference["events"][0]["player_number"] = "0"
        self.assertEqual(self.score()["player_attribution"]["accuracy"], 1)
        self.reference["events"][0]["player_number"] = "05"
        self.prediction["events"][0]["player_number"] = 5
        self.assertEqual(self.score()["player_attribution"]["accuracy"], 0.5)

    def test_worker_integer_jerseys_reject_boolean_negative_and_overflow(self):
        for player in (True, False, -1, -(2 ** 31), 2 ** 31, 23.0):
            with self.subTest(player=player):
                self.prediction["events"][0]["player_number"] = player
                with self.assertRaises(ValueError):
                    self.score()
        self.prediction["events"][0]["player_number"] = 2 ** 31 - 1
        self.reference["events"][0]["player_number"] = str(2 ** 31 - 1)
        self.assertEqual(self.score()["player_attribution"]["accuracy"], 1)

    def test_unsupported_nonshot_aliases_and_shooting_calls_rejected(self):
        for kind in ("reb", "tov", "foul"):
            with self.subTest(kind=kind):
                prediction = copy.deepcopy(self.prediction)
                prediction["events"][0].update(type=kind, shot_type="none", made=False)
                with self.assertRaises(ValueError):
                    evaluation.evaluate(self.reference, prediction)
        self.prediction["events"][0]["type"] = "oreb"
        with self.assertRaises(ValueError):
            self.score()
        self.prediction["events"][0]["shot_type"] = "none"
        for made in (True, 0, "false"):
            self.prediction["events"][0]["made"] = made
            with self.subTest(made=made), self.assertRaises(ValueError):
                self.score()

    def test_maximum_matching_against_bruteforce_tiny_graphs(self):
        for truth_times in itertools.combinations(range(4), 2):
            for prediction_times in itertools.combinations(range(4), 3):
                truth = [{"id": str(index), "time": time, "team": "valley", "kind": "made_fg"}
                         for index, time in enumerate(truth_times)]
                predictions = [{"id": str(index), "time": time, "team": "valley", "kind": "made_fg"}
                               for index, time in enumerate(prediction_times)]
                pairs, adjacency, _, _ = evaluation.match_events(truth, predictions, 1)
                best = 0
                for choices in itertools.product(*[[-1] + candidates for candidates in adjacency]):
                    selected = [choice for choice in choices if choice >= 0]
                    if len(selected) == len(set(selected)):
                        best = max(best, len(selected))
                self.assertEqual(len(pairs), best)

    def test_cli_example_and_exact_file_hashes_without_mutating_inputs(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            evaluation.main(["--example"])
        self.assertEqual(json.loads(output.getvalue())["detection"]["matched"], 2)
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ("truth.json", "predictions.json")]
            for path, document in zip(paths, (self.reference, self.prediction)):
                path.write_text(json.dumps(document))
            original = [path.read_bytes() for path in paths]
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                evaluation.main([str(path) for path in paths])
            report = json.loads(output.getvalue())
            self.assertEqual(report["input_sha256"]["reference"], hashlib.sha256(original[0]).hexdigest())
            self.assertEqual([path.read_bytes() for path in paths], original)


if __name__ == "__main__":
    unittest.main()
