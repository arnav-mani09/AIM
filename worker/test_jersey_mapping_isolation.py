"""CPU-only mapping isolation checks using the real worker and shot splitter."""

import copy
import json
import sys
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shot_events
from worker.test_possession_events import fake_game


class JerseyMappingIsolationTest(unittest.TestCase):
    def setUp(self):
        self.doc = fake_game()
        self.doc["group_centers_lab"] = [
            shot_events._lab(shot_events.JERSEY_BGR[color]).tolist()
            for color in ("light blue", "white")
        ]
        self.window = {"found": True, "start": 10.0, "end": 50.0,
                       "halftime": [20.0, 30.0]}
        self.shots = [{"t": timestamp, "rim": [1700, 200, 1740, 215], "made": True}
                      for timestamp in (5.0, 10.126, 25.0, 40.0, 55.0)]

    def build(self, doc, reverse=False):
        colors = ("white", "light blue") if reverse else ("light blue", "white")
        return shot_events.build_events(doc, *colors, possession=False)

    def test_overlapping_builds_match_serial_without_global_leak(self):
        self.overlapping_builds()

    def test_overlapping_split_failure_does_not_leak_or_change_other_call(self):
        self.overlapping_builds(fail_first=True)

    def overlapping_builds(self, fail_first=False):
        splitter = shot_events.shot_split
        original_groups = splitter.jersey_groups
        real_split = splitter.split
        real_motion = splitter.motion
        first_entered = threading.Event()
        second_split_done = threading.Event()
        first_build_done = threading.Event()
        first_doc, second_doc = copy.deepcopy(self.doc), copy.deepcopy(self.doc)
        active_helpers = []

        def wait(event):
            if not event.wait(10):
                raise TimeoutError("mapping isolation synchronization timed out")

        def synchronized_split(doc, *args, **kwargs):
            active_helpers.append(splitter.jersey_groups)
            if doc is first_doc:
                first_entered.set()
                wait(second_split_done)
                return real_split(doc, *args, **kwargs)
            try:
                result = real_split(doc, *args, **kwargs)
            finally:
                second_split_done.set()
            wait(first_build_done)
            return result

        def first_build():
            try:
                return self.build(first_doc)
            except ValueError as exc:
                if not fail_first:
                    raise
                return str(exc)
            finally:
                first_build_done.set()

        def motion(doc, *args):
            if fail_first and doc is first_doc:
                raise ValueError("synthetic split failure")
            return real_motion(doc, *args)

        try:
            with patch.object(shot_events.game_window, "find_window", return_value=self.window), \
                    patch.object(shot_events.shot_rules, "find_shots",
                                 side_effect=lambda doc: copy.deepcopy(self.shots)):
                expected = [self.build(copy.deepcopy(self.doc), reverse) for reverse in (False, True)]
                if fail_first:
                    expected[0] = "synthetic split failure"
                with patch.object(splitter, "split", side_effect=synchronized_split), \
                        patch.object(splitter, "motion", side_effect=motion), \
                        ThreadPoolExecutor(max_workers=2) as pool:
                    first = pool.submit(first_build)
                    wait(first_entered)
                    second = pool.submit(self.build, second_doc, True)
                    actual = [first.result(timeout=15), second.result(timeout=15)]
                subsequent = self.build(copy.deepcopy(self.doc), True)
            self.assertEqual(actual, expected)
            self.assertIs(splitter.jersey_groups, original_groups)
            self.assertTrue(all(helper is original_groups for helper in active_helpers))
            self.assertEqual(subsequent, expected[1])
        finally:
            splitter.jersey_groups = original_groups

    def test_default_and_explicit_mapping_match_without_mutating_mapping(self):
        splitter = shot_events.shot_split
        game = {"valley_jersey": "light blue", "opponent_jersey": "white"}
        names = {0: "Valley", 1: "Opponent"}
        original_names = dict(names)
        with patch.object(splitter, "jersey_groups", return_value=names) as fallback:
            legacy = splitter.split(self.doc, copy.deepcopy(self.shots), game, (10, 50), [20, 30])
            fallback.assert_called_once_with(self.doc, game)
            fallback.reset_mock()
            explicit_none = splitter.split(self.doc, copy.deepcopy(self.shots), game,
                                           (10, 50), [20, 30], names=None)
            fallback.assert_called_once_with(self.doc, game)
        with patch.object(splitter, "jersey_groups", side_effect=AssertionError("unexpected fallback")):
            explicit = splitter.split(self.doc, copy.deepcopy(self.shots), {},
                                      (10, 50), [20, 30], names=names)
            positional = splitter.split(self.doc, copy.deepcopy(self.shots), {},
                                        (10, 50), [20, 30], names)
        self.assertEqual(legacy, explicit_none)
        self.assertEqual(legacy, explicit)
        self.assertEqual(legacy, positional)
        self.assertEqual(names, original_names)
        self.assertEqual([shot["t"] for shot in explicit[0]], [10.126, 25.0, 40.0])
        self.assertEqual(explicit[1]["warmup_dropped"], 1)

    def test_empty_mapping_is_explicit_not_a_default_request(self):
        with patch.object(shot_events.shot_split, "jersey_groups",
                          side_effect=AssertionError("unexpected fallback")):
            labeled, _ = shot_events.shot_split.split(
                self.doc, copy.deepcopy(self.shots), {}, (10, 50), [20, 30], names={})
        self.assertTrue(all(shot["shooter_jersey"] == "unsure"
                            for shot in labeled if shot["kind"] != "warmup"))

    def test_default_without_halftime_preserves_legacy_call(self):
        splitter = shot_events.shot_split
        with patch.object(splitter, "jersey_groups", return_value={0: "Valley", 1: "Opponent"}) as fallback:
            labeled, _ = splitter.split(self.doc, copy.deepcopy(self.shots), {}, (10, 50))
        fallback.assert_called_once_with(self.doc, {})
        self.assertTrue(labeled)

    def test_worker_passes_same_local_mapping_to_split_and_possession(self):
        import possession_events

        mappings = []
        for colors in (("light blue", "white"), ("white", "light blue"), (None, None)):
            with self.subTest(colors=colors), \
                    patch.object(shot_events.game_window, "find_window", return_value=self.window), \
                    patch.object(shot_events.shot_rules, "find_shots", return_value=copy.deepcopy(self.shots)), \
                    patch.object(shot_events.shot_split, "jersey_groups",
                                 side_effect=AssertionError("worker used global fallback")), \
                    patch.object(shot_events.shot_split, "split", wraps=shot_events.shot_split.split) as split, \
                    patch.object(possession_events, "build_possession",
                                 return_value={"events": [], "info": {}}) as possession:
                result = shot_events.build_events(self.doc, *colors)
            names = split.call_args.kwargs["names"]
            self.assertIs(names, possession.call_args.args[5])
            self.assertEqual(result["teams_guessed"], colors == (None, None))
            mappings.append(names)
        self.assertEqual(mappings, [{0: "Valley", 1: "Opponent"},
                                    {0: "Opponent", 1: "Valley"},
                                    {0: "Valley", 1: "Opponent"}])
        self.assertIsNot(mappings[0], mappings[2])

    def test_evaluator_keeps_global_helper_unchanged_during_success_and_failure(self):
        import makes_eval

        splitter = shot_events.shot_split
        original_groups = splitter.jersey_groups
        real_split = splitter.split
        expected_names, _ = shot_events.group_names(self.doc, *makes_eval.JERSEYS)
        for fail in (False, True):
            with self.subTest(fail=fail):
                def isolated_split(*args, **kwargs):
                    self.assertIs(splitter.jersey_groups, original_groups)
                    self.assertEqual(kwargs["names"], expected_names)
                    if fail:
                        raise ValueError("synthetic evaluation failure")
                    return real_split(*args, **kwargs)

                with patch.object(Path, "read_text", return_value=json.dumps(self.doc)), \
                        patch.object(shot_events.game_window, "find_window", return_value=self.window), \
                        patch.object(shot_events.shot_rules, "find_shots", return_value=copy.deepcopy(self.shots)), \
                        patch.object(splitter, "split", side_effect=isolated_split):
                    if fail:
                        with self.assertRaisesRegex(ValueError, "synthetic evaluation failure"):
                            makes_eval.run_pipeline("mitty", film=False)
                    else:
                        doc, shots = makes_eval.run_pipeline("mitty", film=False)
                        self.assertEqual(doc, self.doc)
                        self.assertTrue(shots)
                self.assertIs(splitter.jersey_groups, original_groups)


if __name__ == "__main__":
    unittest.main()
