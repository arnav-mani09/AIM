"""Synthetic event-adapter time preservation; no film or inference."""

import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import possession_events
import shot_events


class EventTimeIntegrityTest(unittest.TestCase):
    def build(self, times, span=(0.0, 2.0), plays=()):
        shots = [{"t": timestamp, "kind": "FG", "made": True, "team": "Valley"}
                 for timestamp in times]
        info = {"votes": {"a": 1, "b": 0}, "valley_basket_first_half": "left",
                "warmup_dropped": 0, "dead_ball_dropped": 0}
        optional = SimpleNamespace(build_possession=lambda *args: {
            "events": possession_events.site_events(list(plays), film_read=False), "info": {}})
        with patch.object(shot_events.game_window, "find_window", return_value={
                "found": True, "start": span[0], "end": span[1]}), \
                patch.object(shot_events.shot_rules, "find_shots", return_value=[]), \
                patch.object(shot_events.shot_split, "split", return_value=(shots, info)), \
                patch.dict(sys.modules, {"possession_events": optional}):
            return shot_events.build_events({"frames": [[span[1]]]})

    def test_shots_preserve_exact_observation_times_through_json(self):
        times = [1 / 120, 0.123456789, 1.999999999]
        result = json.loads(json.dumps(self.build(times)))
        self.assertEqual([event["t"] for event in result["events"]], times)
        self.assertEqual(result["box_score"]["valley"]["fg_unknown_m"], len(times))
        self.assertIsNone(result["box_score"]["valley"]["pts"])

    def test_distinct_shot_times_do_not_become_duplicate_identities(self):
        times = [1.001, 1.004]
        self.assertEqual([event["t"] for event in self.build(times)["events"]], times)

    def test_possession_adapter_preserves_time_and_input(self):
        raw = [{"type": kind, "t": 1.001 + index / 10000, "team": "Valley"}
               for index, kind in enumerate(("oreb", "dreb", "to", "ast", "stl"))]
        original = copy.deepcopy(raw)
        events = possession_events.site_events(raw, film_read=False)
        self.assertEqual([event["t"] for event in events], [event["t"] for event in raw])
        self.assertEqual([event["hidden"] for event in events], [False, False, False, True, True])
        self.assertEqual(raw, original)

    def test_distinct_play_times_keep_successful_coverage(self):
        plays = [{"type": "to", "t": timestamp, "team": "Valley"} for timestamp in (1.001, 1.004)]
        result = self.build([], plays=plays)
        self.assertEqual([event["t"] for event in result["events"]], [1.001, 1.004])
        self.assertEqual(result["play_coverage"], {"rebounds": "complete", "turnovers": "complete"})
        self.assertEqual(result["box_score"]["valley"]["to"], 2)

    def test_exact_non_centisecond_window_endpoints_remain_valid(self):
        span = (1.004, 1.006)
        result = self.build(list(span), span=span)
        self.assertEqual([event["t"] for event in result["events"]], list(span))

    def test_outside_window_plays_cannot_round_back_inside(self):
        for timestamp in (1.0039, 1.0061):
            with self.subTest(timestamp=timestamp):
                result = self.build([], span=(1.004, 1.006), plays=[{
                    "type": "to", "t": timestamp, "team": "Valley"}])
                self.assertEqual(result["events"], [])
                self.assertEqual(result["play_coverage"], {
                    "rebounds": "unavailable", "turnovers": "unavailable"})
                self.assertIn("ValueError", result["possession"]["error"])

    def test_default_ten_fps_timestamps_are_unchanged(self):
        times = [0.0, 0.1, 1.2, 2.0]
        self.assertEqual([event["t"] for event in self.build(times)["events"]], times)

    def test_exact_duplicates_still_reject(self):
        with self.assertRaisesRegex(ValueError, "Duplicate extracted event"):
            self.build([1.001, 1.001])


if __name__ == "__main__":
    unittest.main()
