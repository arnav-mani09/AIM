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

    def test_failed_possession_diagnostics_do_not_store_exception_payload(self):
        private = "https://film.example/private.mp4?signature=synthetic-private-token"
        result = self.build(error=f"Could not decode {private}\n/private/local/film.mp4")
        serialized = json.dumps(result)
        for secret in (private, "synthetic-private-token", "/private/local/film.mp4"):
            self.assertNotIn(secret, serialized)
        self.assertIn("RuntimeError", result["possession"]["error"])
        self.assertEqual(result["play_coverage"]["rebounds"], "unavailable")


class ShotClassificationFailureTest(unittest.TestCase):
    def build(self, classify):
        self.labeled = [
            {"t": 10.0, "kind": "FG", "team": "Valley", "made": True, "shooter_track": 7},
            {"t": 20.0, "kind": "FG", "team": "Opponent", "made": False, "shooter_track": 8},
            {"t": 30.0, "kind": "FT", "team": "Valley", "made": True},
        ]
        split_info = {"votes": {"left": 10, "right": 0}, "valley_basket_first_half": "left",
                      "warmup_dropped": 0, "dead_ball_dropped": 0}

        def build_possession(doc, labeled, *args):
            self.possession_labeled = labeled
            return {"events": [], "info": {}}

        possession = SimpleNamespace(build_possession=build_possession)
        with patch.object(shot_events.game_window, "find_window", return_value={"found": False}), \
                patch.object(shot_events.shot_rules, "find_shots", return_value=[]), \
                patch.object(shot_events.shot_split, "split", return_value=(self.labeled, split_info)), \
                patch.dict(sys.modules, {"possession_events": possession}), \
                patch("three_point.classify", side_effect=classify):
            return shot_events.build_events({"frames": [[40.0]], "frame_size": [1920, 1080]},
                                            video="synthetic.mp4")

    def test_partial_failure_does_not_publish_geometry_or_changed_shooter(self):
        def fail(doc, labeled, video):
            labeled[0].update(points=3, margin=4.0, arc_source="own frame", take=9.0,
                              court_x=0.0, court_y=24.0, zone="top_of_key_three", shooter_track=99)
            raise OSError("later frame failed")

        result = self.build(fail)
        event = result["events"][0]
        self.assertEqual(event["shot_type"], "fg2")
        self.assertTrue(result["three_point"].startswith("failed:"))
        self.assertEqual(event["parts"]["shot_type"], 0.3)
        self.assertEqual(event["detail"]["shooter_track"], 7)
        for key in ("margin", "arc_source", "take", "court_x", "court_y", "zone"):
            self.assertIsNone(event["detail"][key], key)
        self.assertNotIn("points", self.labeled[0])
        self.assertEqual(self.possession_labeled, self.labeled)
        self.assertEqual(result["box_score"]["valley"]["pts"], 3)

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
        self.assertEqual(result["events"][0]["shot_type"], "fg2")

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
        self.assertEqual(result["events"][0]["shot_type"], "fg2")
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
