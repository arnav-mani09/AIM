"""Checks for the event step's 2-or-3 mapping. Needs the ml environment (numpy, cv2):
    ml/.venv/bin/python -m unittest worker/test_shot_events.py -v
"""

import sys
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ml" / "tools"))
import shot_events  # noqa: E402


class GroupNameEvidenceTest(unittest.TestCase):
    def test_nonfinite_and_non_numeric_centers_cannot_name_teams(self):
        for group in range(2):
            for channel in range(3):
                for value in (float("nan"), float("inf"), -float("inf"), True, "128", None):
                    centers = [[180, 128, 128], [100, 140, 110]]
                    centers[group][channel] = value
                    with self.subTest(group=group, channel=channel, value=value), self.assertRaises(ValueError):
                        shot_events.group_names({"group_centers_lab": centers}, "white", "navy")

    def test_malformed_center_shapes_are_rejected(self):
        for centers in ({}, "invalid", [1, 2], [[180, 128, 128]],
                        [[180, 128, 128]] * 3, [[180, 128], [100, 140]],
                        [[180, 128, 128, 1], [100, 140, 110, 1]]):
            with self.subTest(centers=centers), self.assertRaises(ValueError):
                shot_events.group_names({"group_centers_lab": centers}, "white", "navy")

    def test_invalid_centers_are_rejected_even_without_named_jerseys(self):
        with self.assertRaises(ValueError):
            shot_events.group_names({"group_centers_lab": [[float("nan"), 128, 128], [100, 140, 110]]}, None, None)

    def test_missing_color_evidence_retains_existing_guessed_mapping(self):
        for document in ({}, {"group_centers_lab": None}, {"group_centers_lab": []}):
            with self.subTest(document=document):
                self.assertEqual(shot_events.group_names(document, "white", "navy"),
                                 ({0: "Valley", 1: "Opponent"}, True))

    def test_distance_overflow_is_rejected(self):
        with self.assertRaises(ValueError):
            shot_events.group_names({"group_centers_lab": [[1e308, 1e308, 1e308], [0, 0, 0]]}, "white", "navy")

    def test_finite_opencv_boundary_roundoff_remains_compatible(self):
        document = {"group_centers_lab": [[255.00001525878906] * 3, [0, 0, 0]]}
        self.assertEqual(shot_events.group_names(document, "white", "navy"),
                         ({0: "Valley", 1: "Opponent"}, False))

    def test_invalid_color_metadata_cannot_reach_shot_classification(self):
        document = {"frames": [[10, []]], "group_centers_lab": [[float("nan"), 128, 128], [100, 140, 110]]}
        with patch.object(shot_events.game_window, "find_window", return_value={"found": False}), \
                patch.object(shot_events.shot_rules, "find_shots", return_value=[]), \
                patch.object(shot_events.shot_split, "split") as split:
            with self.assertRaises(ValueError):
                shot_events.build_events(document, "white", "navy", possession=False)
        split.assert_not_called()

    def test_identical_centers_keep_mapping_explicitly_guessed(self):
        document = {"group_centers_lab": [[180, 128, 128], [180, 128, 128]]}
        self.assertEqual(shot_events.group_names(document, "light blue", "white"),
                         ({0: "Valley", 1: "Opponent"}, True))

    def test_identical_jersey_references_cannot_name_distinct_centers(self):
        document = {"group_centers_lab": [[180, 100, 160], [100, 160, 80]]}
        self.assertEqual(shot_events.group_names(document, "white", "white"),
                         ({0: "Valley", 1: "Opponent"}, True))

    def test_distinct_matching_references_preserve_named_and_reversed_groups(self):
        valley = shot_events._lab(shot_events.JERSEY_BGR["light blue"]).tolist()
        opponent = shot_events._lab(shot_events.JERSEY_BGR["white"]).tolist()
        self.assertEqual(shot_events.group_names({"group_centers_lab": [valley, opponent]},
                                                "light blue", "white"),
                         ({0: "Valley", 1: "Opponent"}, False))
        self.assertEqual(shot_events.group_names({"group_centers_lab": [opponent, valley]},
                                                "light blue", "white"),
                         ({0: "Opponent", 1: "Valley"}, False))

    def test_tied_mapping_uses_existing_guessed_confidence(self):
        document = {"group_centers_lab": [[180, 128, 128], [180, 128, 128]]}
        _, guessed = shot_events.group_names(document, "light blue", "white")
        parts = shot_events.confidence_parts({"made": True, "kind": "FG"}, 0.95, guessed)
        self.assertEqual(parts["team"], 0.5)


class ShotTypeConfidenceTest(unittest.TestCase):
    def test_no_call_means_none(self):
        self.assertIsNone(shot_events.shot_type_confidence({"points": None}))
        self.assertIsNone(shot_events.shot_type_confidence({}))

    def test_near_the_line_is_unsure_and_far_is_sure(self):
        on_line = shot_events.shot_type_confidence({"points": 3, "margin": 0.6, "arc_source": "own frame"})
        deep = shot_events.shot_type_confidence({"points": 3, "margin": 6.0, "arc_source": "own frame"})
        inside = shot_events.shot_type_confidence({"points": 2, "margin": -8.0, "arc_source": "own frame"})
        self.assertLess(on_line, 0.7)
        self.assertEqual(deep, 0.95)
        self.assertEqual(inside, 0.95)

    def test_game_average_arc_is_capped(self):
        self.assertEqual(shot_events.shot_type_confidence({"points": 3, "margin": 6.0, "arc_source": "game average"}), 0.85)

    def test_behind_the_basket(self):
        self.assertEqual(shot_events.shot_type_confidence({"points": 2, "margin": None}), 0.6)


class BoxScoreTest(unittest.TestCase):
    def test_independent_category_coverage(self):
        events = [{"type": "oreb", "team": "valley"}, {"type": "to", "team": "opponent"}]
        for category, unknown in (("rebounds", "to"), ("turnovers", "reb")):
            with self.subTest(category=category):
                coverage = {"rebounds": "unavailable", "turnovers": "unavailable", category: "partial"}
                score = shot_events.box_score(events, coverage)
                self.assertIsNone(score["valley"][unknown])
                self.assertIsNone(score["opponent"][unknown])

    def test_threes_count_as_field_goals_and_score_three(self):
        events = [
            {"team": "valley", "shot_type": "fg3", "made": True},
            {"team": "valley", "shot_type": "fg3", "made": False},
            {"team": "valley", "shot_type": "fg2", "made": True},
            {"team": "valley", "shot_type": "ft", "made": True},
            {"team": "valley", "shot_type": "fg3", "made": True, "status": "deleted"},
        ]
        self.assertEqual(shot_events.box_score(events)["valley"],
                         {"fgm": 2, "fga": 3, "fg3m": 1, "fg3a": 2, "ftm": 1, "fta": 1, "pts": 6,
                          "pts_known": 6, "fg_unknown_a": 0, "fg_unknown_m": 0,
                          "point_coverage": "complete", "fg_value_coverage": "complete",
                          "oreb": 0, "dreb": 0, "reb": 0, "to": 0})


class ExtractionCoverageTest(unittest.TestCase):
    def build(self, enabled=True, error=None, info=None):
        possession = SimpleNamespace(build_possession=lambda *args: {"events": [], "info": info or {}})
        if error:
            def fail(*args):
                raise RuntimeError(error)
            possession.build_possession = fail
        split_info = {"votes": {"a": 1, "b": 0}, "valley_basket_first_half": "left",
                      "warmup_dropped": 0, "dead_ball_dropped": 0}
        with patch.object(shot_events.game_window, "find_window", return_value={"found": False}), \
                patch.object(shot_events.shot_rules, "find_shots", return_value=[]), \
                patch.object(shot_events.shot_split, "split", return_value=([], split_info)), \
                patch.dict(sys.modules, {"possession_events": possession}):
            return shot_events.build_events({"frames": [[10]]}, possession=enabled)

    def test_success_empty_is_complete_even_without_info_fields(self):
        result = self.build()
        self.assertEqual(result["play_coverage"], {"rebounds": "complete", "turnovers": "complete"})
        self.assertEqual(result["box_score"]["valley"]["reb"], 0)
        self.assertEqual(result["box_score"]["opponent"]["to"], 0)

    def test_skipped_and_failed_are_unavailable(self):
        for result in (self.build(enabled=False), self.build(error="broken"), self.build(info={"error": "bad"})):
            self.assertEqual(result["play_coverage"], {"rebounds": "unavailable", "turnovers": "unavailable"})
            self.assertIsNone(result["box_score"]["valley"]["reb"])
            self.assertIsNone(result["box_score"]["opponent"]["to"])

    def test_tracker_fallback_is_successful_extraction(self):
        result = self.build(info={"method": "v2", "film_read": False, "film_error": "no film"})
        self.assertEqual(result["play_coverage"]["rebounds"], "complete")

    def test_explicit_category_coverage_is_preserved(self):
        coverage = {"rebounds": "unavailable", "turnovers": "partial"}
        result = self.build(info={"play_coverage": coverage})
        self.assertEqual(result["play_coverage"], coverage)
        for line in result["box_score"].values():
            self.assertIsNone(line["reb"])
            self.assertEqual(line["to"], 0)

    def test_invalid_explicit_coverage_fails_optional_batch_closed(self):
        for coverage in (None, [], {}, {"rebounds": "complete"},
                         {"rebounds": "complete", "turnovers": "accurate"}):
            with self.subTest(coverage=coverage):
                result = self.build(info={"play_coverage": coverage})
                self.assertEqual(result["play_coverage"],
                                 {"rebounds": "unavailable", "turnovers": "unavailable"})
                self.assertIn("ValueError", result["possession"]["error"])

    def test_failed_possession_diagnostics_do_not_store_exception_payload(self):
        private = "https://film.example/private.mp4?signature=synthetic-private-token"
        result = self.build(error=f"Could not decode {private}\n/private/local/film.mp4")
        serialized = json.dumps(result)
        for secret in (private, "synthetic-private-token", "/private/local/film.mp4"):
            self.assertNotIn(secret, serialized)
        self.assertIn("RuntimeError", result["possession"]["error"])
        self.assertEqual(result["play_coverage"]["rebounds"], "unavailable")


class AdapterIntegrityTest(unittest.TestCase):
    def build(self, labeled=None, plays=None, possession_info=None):
        shot = {"t": 10.0, "kind": "FG", "team": "Valley", "made": True}
        info = {"votes": {"left": 1, "right": 0}, "valley_basket_first_half": "left",
                "warmup_dropped": 0, "dead_ball_dropped": 0}
        result = {"events": plays or [], "info": possession_info or {}}
        possession = SimpleNamespace(build_possession=lambda *args: result)

        def classify(doc, labeled, video):
            for event in labeled:
                if event["kind"] == "FG":
                    event.setdefault("points", 2)

        with patch.object(shot_events.game_window, "find_window", return_value={"found": False}), \
                patch.object(shot_events.shot_rules, "find_shots", return_value=[]), \
                patch.object(shot_events, "group_names", return_value=({0: "Valley", 1: "Opponent"}, True)), \
                patch.object(shot_events.shot_split, "split", return_value=(
                    [shot] if labeled is None else labeled, info)), \
                patch.dict(sys.modules, {"possession_events": possession}), \
                patch("three_point.classify", side_effect=classify):
            return shot_events.build_events({"frames": [[60.0]]}, video="synthetic.mp4")

    def test_invalid_shots_fail_closed_instead_of_becoming_persisted_calls(self):
        shot = {"t": 10.0, "kind": "FG", "team": "Valley", "made": True}
        for changes in ({"made": "false"}, {"made": 1}, {"t": float("nan")}, {"t": True},
                        {"t": -1.0}, {"t": 61.0}, {"team": "unsure"},
                        {"points": 4}, {"ball_score": -1.0}, {"rim_score": float("nan")},
                        {"court_x": float("inf")}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.build(labeled=[{**shot, **changes}])

    def test_duplicate_shots_do_not_double_points(self):
        shot = {"t": 10.0, "kind": "FG", "team": "Valley", "made": True}
        with self.assertRaises(ValueError):
            self.build(labeled=[shot, dict(shot)])

    def test_failed_possession_rows_are_not_published(self):
        play = {"type": "oreb", "t": 11.0, "team": "valley", "shot_type": "none",
                "made": False, "confidence": 0.5}
        result = self.build(plays=[play], possession_info={"error": "incomplete"})
        self.assertEqual([event["type"] for event in result["events"]], ["shot"])
        self.assertEqual(result["possession"], {"error": "incomplete"})

    def test_malformed_possession_is_atomic_and_preserves_shots(self):
        play = {"type": "oreb", "t": 11.0, "team": "valley", "shot_type": "none",
                "made": False, "confidence": 0.5}
        for changes in ({"t": float("nan")}, {"t": -1.0}, {"t": 61.0},
                        {"team": "unsure"}, {"made": True}, {"shot_type": "fg3"},
                        {"confidence": float("inf")}, {"type": "shot"}):
            with self.subTest(changes=changes):
                result = self.build(plays=[play, {**play, **changes}])
                self.assertEqual([event["type"] for event in result["events"]], ["shot"])
                self.assertEqual(result["box_score"]["valley"]["pts"], 2)
                self.assertIsNone(result["box_score"]["valley"]["reb"])
                self.assertIn("ValueError", result["possession"]["error"])

    def test_duplicate_plays_do_not_double_rebounds(self):
        play = {"type": "oreb", "t": 11.0, "team": "valley", "shot_type": "none",
                "made": False, "confidence": 0.5}
        result = self.build(plays=[play, dict(play)])
        self.assertEqual(len(result["events"]), 1)
        self.assertIsNone(result["box_score"]["valley"]["reb"])

    def test_assists_and_steals_cannot_become_visible(self):
        plays = [{"type": kind, "t": 11.0, "team": "valley", "shot_type": "none",
                  "made": False, "confidence": 0.5, "hidden": False} for kind in ("ast", "stl")]
        result = self.build(plays=plays)
        self.assertTrue(all(event["hidden"] for event in result["events"] if event["type"] != "shot"))
        self.assertTrue(all(event["hidden"] is False for event in plays))
        self.assertEqual(result["box_score"]["valley"]["pts"], 2)


class TracksAndSplitContractTest(unittest.TestCase):
    def test_missing_or_empty_tracks_fail_instead_of_reporting_zero_stats(self):
        for doc in ({}, {"frame_size": [1920, 1080], "frames": [], "tracks": {}, "fps": 10}):
            with self.subTest(doc=doc), self.assertRaises((KeyError, IndexError, ValueError)):
                shot_events.build_events(doc, possession=False)

    def test_real_split_filters_window_and_halftime_and_restores_group_adapter(self):
        from worker.test_possession_events import fake_game

        doc = fake_game()
        found = [{"t": timestamp, "rim": [1700, 200, 1740, 215], "made": True}
                 for timestamp in (5.0, 10.126, 25.0, 40.0, 55.0)]
        original = shot_events.shot_split.jersey_groups
        with patch.object(shot_events.game_window, "find_window", return_value={
                "found": True, "start": 10.0, "end": 50.0, "halftime": [20.0, 30.0]}), \
                patch.object(shot_events.shot_rules, "find_shots", return_value=found):
            result = shot_events.build_events(doc, possession=False)
        self.assertEqual([event["t"] for event in result["events"]], [10.126, 40.0])
        self.assertEqual([event["team"] for event in result["events"]], ["valley", "opponent"])
        self.assertEqual(result["dropped"]["warmup"], 1)
        self.assertIs(shot_events.shot_split.jersey_groups, original)

    def test_split_exception_restores_group_adapter(self):
        original = shot_events.shot_split.jersey_groups
        with patch.object(shot_events.game_window, "find_window", return_value={"found": False}), \
                patch.object(shot_events.shot_rules, "find_shots", return_value=[]), \
                patch.object(shot_events.shot_split, "split", side_effect=ValueError("invalid split")):
            with self.assertRaises(ValueError):
                shot_events.build_events({"frames": [[60.0]]}, possession=False)
        self.assertIs(shot_events.shot_split.jersey_groups, original)


class ShotClassificationFailureTest(unittest.TestCase):
    def build(self, classify, video="synthetic.mp4", possession_result=None):
        self.labeled = [
            {"t": 10.0, "kind": "FG", "team": "Valley", "made": True, "shooter_track": 7},
            {"t": 20.0, "kind": "FG", "team": "Opponent", "made": False, "shooter_track": 8},
            {"t": 30.0, "kind": "FT", "team": "Valley", "made": True},
        ]
        split_info = {"votes": {"left": 10, "right": 0}, "valley_basket_first_half": "left",
                      "warmup_dropped": 0, "dead_ball_dropped": 0}

        def build_possession(doc, labeled, *args):
            self.possession_labeled = labeled
            return possession_result if possession_result is not None else {"events": [], "info": {}}

        possession = SimpleNamespace(build_possession=build_possession)
        with patch.object(shot_events.game_window, "find_window", return_value={"found": False}), \
                patch.object(shot_events.shot_rules, "find_shots", return_value=[]), \
                patch.object(shot_events.shot_split, "split", return_value=(self.labeled, split_info)), \
                patch.dict(sys.modules, {"possession_events": possession}), \
                patch("three_point.classify", side_effect=classify):
            return shot_events.build_events({"frames": [[40.0]], "frame_size": [1920, 1080]},
                                            video=video)

    def test_unavailable_arc_is_not_reported_as_missing_takeoff(self):
        def classify(doc, labeled, video):
            labeled[0].update(points=None, take=9.0, arc_source="unavailable arc")
            labeled[1].update(points=3, take=19.0, margin=4.0, arc_source="own frame")

        result = self.build(classify)
        self.assertEqual(result["three_point"], "ran: 1 of 2 field goals with unresolved point values")
        self.assertEqual(result["events"][0]["detail"]["take"], 9.0)
        self.assertEqual(result["events"][0]["shot_type"], "fg_unknown")
        self.assertEqual(result["events"][1]["shot_type"], "fg3")

    def test_partial_failure_does_not_publish_geometry_or_changed_shooter(self):
        def fail(doc, labeled, video):
            labeled[0].update(points=3, margin=4.0, arc_source="own frame", take=9.0,
                              court_x=0.0, court_y=24.0, zone="top_of_key_three", shooter_track=99)
            raise OSError("later frame failed")

        result = self.build(fail)
        event = result["events"][0]
        self.assertEqual(event["shot_type"], "fg_unknown")
        self.assertTrue(result["three_point"].startswith("failed:"))
        self.assertEqual(event["parts"]["shot_type"], 0.3)
        self.assertEqual(event["detail"]["shooter_track"], 7)
        for key in ("margin", "arc_source", "take", "court_x", "court_y", "zone"):
            self.assertIsNone(event["detail"][key], key)
        self.assertNotIn("points", self.labeled[0])
        self.assertEqual(self.possession_labeled, self.labeled)
        self.assertIsNone(result["box_score"]["valley"]["pts"])
        self.assertEqual(result["box_score"]["valley"]["pts_known"], 1)

    def test_failed_classifier_diagnostics_do_not_store_exception_payload(self):
        private = "https://film.example/private.mp4?signature=synthetic-private-token"

        def fail(doc, labeled, video):
            raise OSError(f"Cannot read {private}\n/private/local/film.mp4")

        result = self.build(fail)
        serialized = json.dumps(result)
        for secret in (private, "synthetic-private-token", "/private/local/film.mp4"):
            self.assertNotIn(secret, serialized)
        self.assertIn("OSError", result["three_point"])
        self.assertTrue(result["three_point"].startswith("failed:"))
        self.assertEqual(result["events"][0]["shot_type"], "fg_unknown")

    def test_real_classifier_partial_failure_is_rolled_back(self):
        import three_point

        classify = three_point.classify
        cap = SimpleNamespace(isOpened=lambda: True)
        with patch.object(three_point.cv2, "VideoCapture", return_value=cap), \
                patch.object(three_point, "team_groups", return_value={}), \
                patch.object(three_point, "find_takeoff", side_effect=[None, OSError("later takeoff failed")]), \
                patch.object(three_point, "no_takeoff_points", return_value=3):
            result = self.build(classify)
        self.assertTrue(result["three_point"].startswith("failed:"))
        self.assertEqual(result["events"][0]["shot_type"], "fg_unknown")
        self.assertIsNone(result["events"][0]["detail"]["arc_source"])
        self.assertNotIn("points", self.labeled[0])

    def test_success_keeps_classification_and_shooter_updates(self):
        def classify(doc, labeled, video):
            labeled[0].update(points=3, margin=4.0, arc_source="own frame", take=9.0,
                              court_x=0.0, court_y=24.0, zone="top_of_key_three", shooter_track=99)
            labeled[1].update(points=2, margin=-4.0, arc_source="own frame")

        result = self.build(classify)
        self.assertTrue(result["three_point"].startswith("ran:"))
        self.assertEqual([event["shot_type"] for event in result["events"]], ["fg3", "fg2", "ft"])
        self.assertEqual(result["events"][0]["detail"]["shooter_track"], 99)
        self.assertEqual(result["events"][0]["detail"]["zone"], "top_of_key_three")
        self.assertEqual(result["events"][0]["parts"]["shot_type"], 0.95)
        self.assertEqual(self.possession_labeled[0]["shooter_track"], 99)
        self.assertEqual(self.possession_labeled[0]["points"], 3)
        self.assertEqual(result["box_score"]["valley"]["pts"], 4)


class UnknownPointAvailabilityTest(unittest.TestCase):
    build = ShotClassificationFailureTest.build

    def test_no_film_never_defaults_to_two(self):
        def forbidden(*args):
            self.fail("classifier must not run without film")

        result = self.build(forbidden, video=None)
        self.assertEqual([event["shot_type"] for event in result["events"]],
                         ["fg_unknown", "fg_unknown", "ft"])
        self.assertEqual(result["three_point"], "not run")
        self.assertIsNone(result["box_score"]["valley"]["pts"])

    def test_successful_unresolved_and_known_call_remain_distinct(self):
        def classify(doc, labeled, video):
            labeled[0].update(points=None, arc_source="invalid rim")
            labeled[1].update(points=3, margin=None)

        result = self.build(classify)
        self.assertEqual([event["shot_type"] for event in result["events"]],
                         ["fg_unknown", "fg3", "ft"])
        self.assertEqual(result["events"][0]["parts"]["shot_type"], 0.5)
        self.assertEqual(result["events"][1]["parts"]["shot_type"], 0.6)
        self.assertEqual(self.possession_labeled[0]["points"], None)
        self.assertEqual(result["play_coverage"], {"rebounds": "complete", "turnovers": "complete"})

    def test_reruns_keep_per_shot_source_and_version(self):
        for points in (None, 2, 3):
            def classify(doc, labeled, video):
                labeled[0]["points"] = points

            with self.subTest(points=points):
                result = self.build(classify)
                self.assertEqual(result["version"], 5)
                self.assertTrue(all(event["point_value_source"] == "model" for event in result["events"]))
                self.assertNotIn("points", self.labeled[0])
                self.assertEqual(result["events"][0]["shot_type"],
                                 {None: "fg_unknown", 2: "fg2", 3: "fg3"}[points])

    def test_invalid_classifier_values_outcomes_and_times_fail_closed(self):
        for changes in ({"points": 4}, {"points": "2"}, {"points": True},
                        {"points": []}, {"points": {}},
                        {"points": float("nan")}, {"points": float("inf")},
                        {"made": 1}, {"t": -1}, {"t": float("nan")}):
            def classify(doc, labeled, video):
                labeled[0].update(changes)

            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.build(classify)

    def test_supported_missing_margin_heuristics_remain_known(self):
        for points in (2, 3):
            def classify(doc, labeled, video):
                labeled[0].update(points=points, margin=None, take=None, arc_source="no takeoff")

            with self.subTest(points=points):
                result = self.build(classify)
                event = result["events"][0]
                self.assertEqual(event["shot_type"], f"fg{points}")
                self.assertEqual(event["parts"]["shot_type"], 0.6)
                self.assertEqual(result["box_score"]["valley"]["pts"], points + 1)

    def test_unknown_points_do_not_establish_or_remove_play_coverage(self):
        plays = [{"type": kind, "t": 11.0, "team": "valley", "shot_type": "none",
                  "made": False, "confidence": 0.5} for kind in ("oreb", "to", "ast", "stl")]
        for error in (None, "incomplete"):
            with self.subTest(error=error):
                result = self.build(None, video=None, possession_result={
                    "events": plays, "info": {"error": error} if error else {}})
                expected = "unavailable" if error else "complete"
                self.assertEqual(result["play_coverage"], dict.fromkeys(("rebounds", "turnovers"), expected))
                line = result["box_score"]["valley"]
                self.assertIsNone(line["pts"])
                self.assertEqual(line["pts_known"], 1)
                self.assertEqual((line["oreb"], line["to"]), (None, None) if error else (1, 1))
                for event in result["events"]:
                    if event["type"] != "shot":
                        self.assertNotIn("point_value_source", event)
                        if event["type"] in ("ast", "stl"):
                            self.assertTrue(event["hidden"])
                self.assertEqual(result["box_score"]["opponent"]["pts"], 0)
                self.assertEqual(result["box_score"]["opponent"]["point_coverage"], "complete")

    def test_box_score_point_and_value_coverage_truth_table(self):
        for made in (False, True):
            for known in ([], [{"team": "valley", "shot_type": "fg2", "made": False}],
                          [{"team": "valley", "shot_type": "fg3", "made": True}],
                          [{"team": "valley", "shot_type": "ft", "made": True}]):
                with self.subTest(made=made, known=known):
                    events = known + [{"team": "valley", "shot_type": "fg_unknown", "made": made}]
                    line = shot_events.box_score(events, False)["valley"]
                    points = sum({"fg2": 2, "fg3": 3, "ft": 1}[event["shot_type"]]
                                 for event in known if event["made"])
                    self.assertEqual(line["pts_known"], points)
                    self.assertEqual(line["pts"], None if made else points)
                    self.assertEqual(line["point_coverage"],
                                     ("partial" if points else "unavailable") if made else "complete")
                    self.assertEqual(line["fg_value_coverage"],
                                     "partial" if any(event["shot_type"] != "ft" for event in known)
                                     else "unavailable")
                    self.assertEqual((line["fg_unknown_a"], line["fg_unknown_m"]), (1, int(made)))
                    self.assertEqual(line["fga"], 1 + sum(event["shot_type"] != "ft" for event in known))
                    self.assertEqual(line["fgm"], int(made) + sum(
                        event["made"] and event["shot_type"] != "ft" for event in known))
                    self.assertEqual(line["fg3a"], sum(event["shot_type"] == "fg3" for event in known))
                    self.assertEqual(line["fg3m"], sum(
                        event["shot_type"] == "fg3" and event["made"] for event in known))
                    self.assertIsNone(line["reb"])

    def test_hidden_deleted_unknowns_do_not_poison_exact_points(self):
        events = [{"team": "valley", "shot_type": "fg_unknown", "made": True, **flags}
                  for flags in ({"hidden": True}, {"status": "deleted"})]
        for line in shot_events.box_score(events).values():
            self.assertEqual((line["pts"], line["pts_known"], line["fga"], line["fg_unknown_m"]), (0, 0, 0, 0))
            self.assertEqual((line["point_coverage"], line["fg_value_coverage"]), ("complete", "complete"))


class CourtSpotTest(unittest.TestCase):
    """Court spots from the unsquashed arc. A circle arc (a == b) at the rim's floor point makes
    the picture and the court line up, so directions can be read off directly."""

    def setUp(self):
        import three_point
        self.tp = three_point
        r = 100.0
        self.arc = ((three_point.BX, three_point.BY, r, r, 0.0), 1.0)
        self.r = r

    def spot(self, side, dx, dy, dist=None):
        return self.tp.court_spot(self.arc, side, self.tp.BX + dx, self.tp.BY + dy, dist)

    def test_straight_out_is_the_top_of_the_key(self):
        x, y = self.spot("left", self.r * 1.2, 0)
        self.assertAlmostEqual(x, 0.0)
        self.assertAlmostEqual(y, round(19.75 * 1.2, 1))
        x, y = self.spot("right", -self.r * 1.2, 0, 24.0)
        self.assertEqual((x, y), (0.0, 24.0))

    def test_sides_follow_the_basket(self):
        # Near the camera (lower in the picture) is your left at the left basket, your right at the right one.
        self.assertLess(self.spot("left", 10, 50)[0], 0)
        self.assertGreater(self.spot("right", -10, 50)[0], 0)

    def test_behind_the_rim_is_kept_on_the_court(self):
        x, y = self.spot("left", -30, 80, 20.0)
        self.assertGreaterEqual(y, 0)
        self.assertAlmostEqual((x * x + y * y) ** 0.5, 20.0, places=0)

    def test_distance_is_capped(self):
        x, y = self.spot("left", 500, 0, 80.0)
        self.assertEqual(y, 45.0)

    def test_zones_agree_with_the_call(self):
        zone = self.tp.zone_of
        self.assertEqual(zone(0, 2, 2), "restricted_area")
        self.assertEqual(zone(3, 9, 2), "paint")
        self.assertEqual(zone(-12, 10, 2), "mid_range_left")
        self.assertEqual(zone(-21, 2, 3), "corner_three_left")
        self.assertEqual(zone(16, 14, 3), "wing_three_right")
        self.assertEqual(zone(2, 22, 3), "top_of_key_three")
        # A 2 at 21 ft (feet on the line) is still a 2-point zone.
        self.assertEqual(zone(15, 15, 2), "mid_range_right")


if __name__ == "__main__":
    unittest.main()
