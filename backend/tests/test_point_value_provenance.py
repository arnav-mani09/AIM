"""Synthetic historical producer shapes; no database, film, or inference required.

Run: cd backend && .venv/bin/python -m unittest tests.test_point_value_provenance -v
"""

import unittest
from copy import deepcopy

from app.models import ShotEvent
from app.services.point_value_provenance import resolve_point_value


def legacy(kind="fg2", version=4, certainty=0.95, **detail):
    return {
        "shot_type": kind,
        "original": {
            "shot_type": kind, "version": version,
            "parts": {"shot_type": certainty}, "detail": detail,
        },
    }


class PointValueProvenanceTest(unittest.TestCase):
    def assert_call(self, event, kind, source):
        self.assertEqual(resolve_point_value(event), {
            "shot_type": kind, "point_value_source": source,
        })

    def test_explicit_sources_respect_all_supported_kinds(self):
        for source in ("manual", "model", "legacy_unresolved"):
            for kind in ("fg2", "fg3", "fg_unknown", "ft"):
                with self.subTest(source=source, kind=kind):
                    event = {"shot_type": kind, "point_value_source": source}
                    expected = "fg_unknown" if source == "legacy_unresolved" and kind != "ft" else kind
                    self.assert_call(event, expected, source)

    def test_version_one_fixture_has_no_point_classification(self):
        event = legacy(version=1, certainty=0.3, evidence=2, shooter_track=7)
        self.assert_call(event, "fg_unknown", "legacy_unresolved")
        event["original"]["parts"] = {"attempt": 0.8}
        event["original"]["detail"].update(court_x=-6.5, court_y=12, zone="mid_range_left")
        self.assert_call(event, "fg_unknown", "legacy_unresolved")

    def test_known_legacy_threes_and_free_throws_survive(self):
        for kind in ("ft", "fg3"):
            for event in ({"shot_type": kind}, legacy(kind=kind, version=1, certainty=0.3)):
                with self.subTest(event=event):
                    self.assert_call(event, kind, "model")

    def test_original_null_is_manual_but_missing_is_not(self):
        for kind in ("fg2", "fg3", "ft", "fg_unknown"):
            self.assert_call({"shot_type": kind, "original": None}, kind, "manual")
        for event in ({"shot_type": "fg2"}, {"shot_type": "fg2", "original": {}},
                      {"shot_type": "fg2", "original": {"shot_type": None}}):
            self.assert_call(event, "fg_unknown", "legacy_unresolved")

    def test_kind_change_is_manual_even_without_review_status(self):
        for before in ("fg2", "fg3", "ft", "fg_unknown"):
            for after in ("fg2", "fg3", "ft", "fg_unknown"):
                if before != after:
                    with self.subTest(before=before, after=after):
                        event = legacy(kind=before, certainty=0.3)
                        event["shot_type"] = after
                        self.assert_call(event, after, "manual")

    def test_same_value_review_team_fix_and_swap_do_not_prove_value(self):
        for status in ("draft", "fixed", "confirmed", "deleted"):
            for certainty in (0.3, 0.5, 0.6, 0.95, 1.0):
                with self.subTest(status=status, certainty=certainty):
                    event = legacy(certainty=certainty)
                    event.update(status=status, team="opponent", updated_by_id=9,
                                 confidence=1.0, teams_swapped=True, three_point="ran: all classified")
                    event["original"].update(team="valley", confidence=0.8)
                    self.assert_call(event, "fg_unknown", "legacy_unresolved")
                    event["point_value_source"] = "manual"
                    self.assert_call(event, "fg2", "manual")

    def test_recognized_arc_classifications_across_versions(self):
        for version in (2, 3, 4):
            for source, margin, certainty in (("own frame", -4.0, 0.95),
                                               ("game average", -4.0, 0.85),
                                               ("own frame", 0.0, 0.55),
                                               ("own frame", 0.5, 0.62)):
                with self.subTest(version=version, source=source, margin=margin):
                    self.assert_call(legacy(version=version, certainty=certainty,
                                            arc_source=source, margin=margin), "fg2", "model")

    def test_historical_marginless_calls_are_not_blanket_unknown(self):
        for version in (2, 3, 4):
            for source in ("no takeoff", "behind basket"):
                self.assert_call(legacy(version=version, certainty=0.6,
                                        arc_source=source, margin=None), "fg2", "model")

    def test_known_fallbacks_override_stale_geometry(self):
        for certainty in (0.3, 0.5):
            for source, margin in (("own frame", -4), ("no takeoff", None),
                                   ("behind basket", None), ("invalid arc", None)):
                with self.subTest(certainty=certainty, source=source):
                    self.assert_call(legacy(certainty=certainty, arc_source=source, margin=margin),
                                     "fg_unknown", "legacy_unresolved")

    def test_incomplete_unknown_and_inconsistent_evidence_is_unresolved(self):
        events = [
            legacy(version=1, arc_source="own frame", margin=-4),
            legacy(version=5, arc_source="own frame", margin=-4),
            legacy(version=True, arc_source="own frame", margin=-4),
            legacy(version="4", arc_source="own frame", margin=-4),
            legacy(arc_source="future classifier", margin=-4),
            legacy(arc_source="invalid rim", margin=None),
            legacy(arc_source="invalid arc", margin=None),
            legacy(arc_source="own frame", margin=4),
            legacy(arc_source="own frame", margin=None),
            legacy(arc_source="own frame", margin=-1),
            legacy(certainty=0.6, arc_source="no takeoff"),
            legacy(certainty=0.95, arc_source="no takeoff", margin=None),
            legacy(certainty=0.6, arc_source="behind basket", margin=-1),
        ]
        for value in (float("nan"), float("inf"), float("-inf"), True, "-4", [], {}):
            events.append(legacy(arc_source="own frame", margin=value))
            events.append(legacy(certainty=value, arc_source="own frame", margin=-4))
        for field in ("parts", "detail"):
            for value in (None, [], "bad"):
                event = legacy(arc_source="own frame", margin=-4)
                event["original"][field] = value
                events.append(event)
        for event in events:
            with self.subTest(event=event):
                self.assert_call(event, "fg_unknown", "legacy_unresolved")

    def test_new_unknown_without_explicit_source_stays_unknown(self):
        self.assert_call(legacy(kind="fg_unknown"), "fg_unknown", "legacy_unresolved")

    def test_unsupported_current_enums_fail_closed(self):
        for kind in (None, "none", "FG2", "", 2, True, [], {}):
            for source in (None, "model", "manual", "legacy_unresolved"):
                with self.subTest(kind=kind, source=source), self.assertRaises(ValueError):
                    resolve_point_value({"shot_type": kind, "point_value_source": source})
        for source in ("", "MODEL", "automatic", 0, False, [], {}):
            with self.subTest(source=source), self.assertRaises(ValueError):
                resolve_point_value({"shot_type": "fg2", "point_value_source": source})
        with self.assertRaises(ValueError):
            resolve_point_value({})

    def test_malformed_original_and_unsupported_original_kind_fail_closed(self):
        for original in ([], "bad", False, 0, {"shot_type": "none"}, {"shot_type": 2}):
            with self.subTest(original=original), self.assertRaises(ValueError):
                resolve_point_value({"shot_type": "fg2", "original": original})

    def test_null_source_uses_legacy_resolution(self):
        event = legacy(arc_source="own frame", margin=-4)
        event["point_value_source"] = None
        self.assert_call(event, "fg2", "model")

    def test_existing_orm_without_provenance_attribute_and_unset_original(self):
        event = ShotEvent(shot_type="fg2")
        self.assertNotIn("point_value_source", event.__dict__)
        self.assert_call(event, "fg_unknown", "legacy_unresolved")
        event.original = None
        self.assert_call(event, "fg2", "manual")
        event.original = legacy(arc_source="own frame", margin=-4)["original"]
        self.assert_call(event, "fg2", "model")
        event.point_value_source = "manual"
        self.assert_call(event, "fg2", "manual")

    def test_resolution_never_mutates_input_or_original(self):
        for event in (legacy(arc_source="own frame", margin=-4), legacy(certainty=0.3),
                      {"shot_type": "fg2", "original": None}):
            snapshot = deepcopy(event)
            original = event["original"]
            resolve_point_value(event)
            self.assertEqual(event, snapshot)
            self.assertIs(event["original"], original)
        event = ShotEvent(**legacy(certainty=0.3))
        snapshot = deepcopy(event.original)
        original = event.original
        resolve_point_value(event)
        self.assertEqual(event.original, snapshot)
        self.assertIs(event.original, original)
        self.assertEqual(event.shot_type, "fg2")


if __name__ == "__main__":
    unittest.main()
