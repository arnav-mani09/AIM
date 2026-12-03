import copy
import unittest
from itertools import product
from types import SimpleNamespace

from app.services.point_value_provenance import resolve_point_value
from app.services.point_values import point_summary


COUNT_FIELDS = (
    "fg2a", "fg2m", "fg3a", "fg3m", "fg_unknown_a", "fg_unknown_m",
    "fta", "ftm", "fga", "fgm", "pts_known",
)


def shot(kind, made, **fields):
    return dict(shot_type=kind, made=made, **fields)


class PointValuesTest(unittest.TestCase):
    def test_audit_truth_table(self):
        cases = (
            ([], 0, 0, "complete", "complete"),
            ([shot("fg_unknown", False)], 0, 0, "complete", "unavailable"),
            ([shot("fg_unknown", True)], 0, None, "unavailable", "unavailable"),
            ([shot("ft", True), shot("fg_unknown", True)], 1, None, "partial", "unavailable"),
            ([shot("fg2", True), shot("fg_unknown", False)], 2, 2, "complete", "partial"),
            ([shot("fg3", True), shot("fg_unknown", True)], 3, None, "partial", "partial"),
        )
        for events, known, points, point_coverage, fg_coverage in cases:
            with self.subTest(events=events):
                summary = point_summary(events)
                self.assertEqual(summary["pts_known"], known)
                self.assertEqual(summary["pts"], points)
                self.assertEqual(summary["point_coverage"], point_coverage)
                self.assertEqual(summary["fg_value_coverage"], fg_coverage)

    def test_empty_output_has_exact_canonical_fields(self):
        self.assertEqual(point_summary([]), {
            **dict.fromkeys(COUNT_FIELDS, 0),
            "pts": 0, "point_coverage": "complete", "fg_value_coverage": "complete",
        })

    def test_explicit_kind_counts_and_scoring(self):
        events = [shot(kind, made) for kind, made in product(
            ("fg2", "fg3", "fg_unknown", "ft"), (False, True),
        )]
        self.assertEqual(point_summary(events), {
            "fg2a": 2, "fg2m": 1, "fg3a": 2, "fg3m": 1,
            "fg_unknown_a": 2, "fg_unknown_m": 1, "fta": 2, "ftm": 1,
            "fga": 6, "fgm": 3, "pts_known": 6, "pts": None,
            "point_coverage": "partial", "fg_value_coverage": "partial",
        })

    def test_all_single_kind_outcomes(self):
        for kind, made in product(("fg2", "fg3", "fg_unknown", "ft"), (False, True)):
            with self.subTest(kind=kind, made=made):
                summary = point_summary([shot(kind, made)])
                prefix = "fg_unknown_" if kind == "fg_unknown" else kind
                self.assertEqual(summary[prefix + "a"], 1)
                self.assertEqual(summary[prefix + "m"], int(made))
                self.assertEqual(summary["fga"], int(kind != "ft"))
                self.assertEqual(summary["fgm"], int(kind != "ft" and made))
                expected_known = {"fg2": 2, "fg3": 3, "fg_unknown": 0, "ft": 1}[kind] * made
                self.assertEqual(summary["pts_known"], expected_known)
                self.assertEqual(summary["pts"], None if kind == "fg_unknown" and made else expected_known)

    def test_known_misses_do_not_establish_known_scoring(self):
        summary = point_summary([
            shot("fg2", False), shot("fg3", False), shot("ft", False), shot("fg_unknown", True),
        ])
        self.assertEqual(summary["pts_known"], 0)
        self.assertIsNone(summary["pts"])
        self.assertEqual(summary["point_coverage"], "unavailable")
        self.assertEqual(summary["fg_value_coverage"], "partial")

    def test_ft_only_is_complete_and_does_not_classify_unknown_fg(self):
        for made in (False, True):
            with self.subTest(made=made):
                summary = point_summary([shot("ft", made)])
                self.assertEqual(summary["fg_value_coverage"], "complete")
                mixed = point_summary([shot("ft", made), shot("fg_unknown", False)])
                self.assertEqual(mixed["fg_value_coverage"], "unavailable")
                self.assertEqual(mixed["pts"], int(made))

    def test_team_filtered_additivity_and_independence(self):
        events = [
            shot("fg2", True, team="valley"), shot("ft", True, team="valley"),
            shot("fg3", False, team="valley"), shot("fg_unknown", False, team="valley"),
            shot("fg_unknown", True, team="opponent"), shot("fg3", False, team="opponent"),
        ]
        teams = {
            team: point_summary(event for event in events if event["team"] == team)
            for team in ("valley", "opponent")
        }
        combined = point_summary(events)
        for field in COUNT_FIELDS:
            with self.subTest(field=field):
                self.assertEqual(combined[field], sum(summary[field] for summary in teams.values()))
        self.assertEqual(teams["valley"]["pts"], 3)
        self.assertEqual(teams["valley"]["point_coverage"], "complete")
        self.assertIsNone(teams["opponent"]["pts"])
        self.assertEqual(teams["opponent"]["point_coverage"], "unavailable")
        self.assertIsNone(combined["pts"])
        self.assertEqual(combined["point_coverage"], "partial")
        self.assertEqual(combined["fg_value_coverage"], "partial")

    def test_deleted_and_nonshot_events_are_ignored(self):
        ignored = [{"status": "deleted"}, shot("invalid", "invalid", status="deleted")]
        ignored.extend({"type": kind, "shot_type": "none", "made": None}
                       for kind in ("oreb", "dreb", "to", "stl", "ast"))
        self.assertEqual(point_summary(ignored), point_summary([]))
        self.assertEqual(point_summary([shot("fg3", True), *ignored]), point_summary([shot("fg3", True)]))

    def test_deleting_and_restoring_unknown_make(self):
        unknown = shot("fg_unknown", True, status="deleted")
        known = shot("fg2", True)
        self.assertEqual(point_summary([known, unknown])["pts"], 2)
        unknown["status"] = "fixed"
        summary = point_summary([known, unknown])
        self.assertIsNone(summary["pts"])
        self.assertEqual(summary["fg_unknown_m"], 1)

    def test_all_active_review_statuses_participate(self):
        for status in ("active", "draft", "fixed", "confirmed"):
            with self.subTest(status=status):
                self.assertEqual(point_summary([shot("fg2", True, status=status)])["pts"], 2)

    def test_unsupported_or_missing_kind_raises(self):
        for kind in (None, "none", "", "FG2", "fg4", 2, False, [], {}):
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(ValueError, "Unsupported active shot kind"):
                    point_summary([shot("fg2", True), shot(kind, True)])
        with self.assertRaises(ValueError):
            point_summary([{"made": True}])

    def test_made_must_be_bool_without_coercion(self):
        for kind, made in product(("fg2", "fg3", "fg_unknown", "ft"),
                                  (None, 0, 1, 0.0, 1.0, "true", "false", [], {})):
            with self.subTest(kind=kind, made=made):
                with self.assertRaisesRegex(ValueError, "made must be a bool"):
                    point_summary([shot(kind, made)])
        with self.assertRaisesRegex(ValueError, "made must be a bool"):
            point_summary([{"shot_type": "fg2"}])

    def test_malformed_events_and_explicit_null_defaults_are_rejected(self):
        for event in (None, True, 3, "shot", [], {}, object()):
            with self.subTest(event=event):
                with self.assertRaises(ValueError):
                    point_summary([event])
        for field, value in product(("type", "status"), (None, "", False, 1, [], {})):
            with self.subTest(field=field, value=value):
                with self.assertRaises(ValueError):
                    point_summary([shot("fg2", True, **{field: value})])
        for events in (None, 3, True):
            with self.subTest(events=events):
                with self.assertRaises(ValueError):
                    point_summary(events)

    def test_generator_dict_attribute_and_orm_compatibility(self):
        from app.models.shot_event import ShotEvent

        dictionaries = [shot("fg2", True), shot("fg_unknown", False), shot("ft", True)]
        objects = [SimpleNamespace(**event) for event in dictionaries]
        orm_events = [ShotEvent(type="shot", status="draft", **event) for event in dictionaries]
        expected = point_summary(dictionaries)
        for events in (objects, orm_events, (event for event in dictionaries),
                       [dictionaries[0], objects[1], orm_events[2]]):
            with self.subTest(container=type(events).__name__):
                self.assertEqual(point_summary(events), expected)

    def test_reduction_is_pure_and_outputs_are_independent(self):
        events = [shot("fg_unknown", False, original={"shot_type": "fg2"}), shot("ft", True)]
        before = copy.deepcopy(events)
        first = point_summary(events)
        self.assertEqual(events, before)
        first["pts_known"] = 999
        self.assertEqual(point_summary(events)["pts_known"], 1)

    def test_provenance_projection_keeps_fallback_basket_without_inventing_two_points(self):
        fallback = shot("fg2", True, status="fixed", original={
            "shot_type": "fg2", "version": 4,
            "parts": {"shot_type": 0.3}, "detail": {},
        })
        known = shot("fg3", True, point_value_source="model")
        before = copy.deepcopy([fallback, known])
        canonical = [{**event, **resolve_point_value(event)} for event in (fallback, known)]
        summary = point_summary(canonical)
        self.assertEqual((summary["fga"], summary["fgm"], summary["fg_unknown_m"]), (2, 2, 1))
        self.assertEqual(summary["pts_known"], 3)
        self.assertIsNone(summary["pts"])
        self.assertEqual(summary["point_coverage"], "partial")
        self.assertEqual([fallback, known], before)

        selected = {**fallback, "point_value_source": "manual"}
        corrected = [{**event, **resolve_point_value(event)} for event in (selected, known)]
        self.assertEqual(point_summary(corrected)["pts"], 5)
        self.assertEqual(selected["original"], fallback["original"])

    def test_unresolved_miss_does_not_invalidate_known_points_after_projection(self):
        events = [shot("fg2", False), shot("ft", True, original=None)]
        canonical = [{**event, **resolve_point_value(event)} for event in events]
        summary = point_summary(canonical)
        self.assertEqual((summary["fga"], summary["fgm"], summary["fg_unknown_a"]), (1, 0, 1))
        self.assertEqual(summary["pts"], 1)
        self.assertEqual(summary["point_coverage"], "complete")
        self.assertEqual(summary["fg_value_coverage"], "unavailable")


if __name__ == "__main__":
    unittest.main()
