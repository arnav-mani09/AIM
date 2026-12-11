"""Pure point arithmetic for already-canonicalized observed shot events."""

from collections.abc import Iterable, Mapping
from typing import Literal, TypedDict


Coverage = Literal["complete", "partial", "unavailable"]


class PointSummary(TypedDict):
    fg2a: int
    fg2m: int
    fg3a: int
    fg3m: int
    fg_unknown_a: int
    fg_unknown_m: int
    fta: int
    ftm: int
    fga: int
    fgm: int
    pts_known: int
    pts: int | None
    point_coverage: Coverage
    fg_value_coverage: Coverage


def _field(event: object, name: str, default: object = None) -> object:
    return event.get(name, default) if isinstance(event, Mapping) else getattr(event, name, default)


def point_summary(events: Iterable[object]) -> PointSummary:
    """Reduce canonical dict/ORM shots, without resolving provenance or extraction status.

    Callers must canonicalize kinds before use, including legacy source-null rows,
    and select their own team/cohort. Unknown made FGs make the exact total null.
    Invalid active shots raise ValueError rather than being omitted or coerced.
    """
    try:
        iterator = iter(events)
    except TypeError as error:
        raise ValueError("events must be an iterable of canonical shot events") from error

    counts = {name: 0 for name in (
        "fg2a", "fg2m", "fg3a", "fg3m", "fg_unknown_a", "fg_unknown_m", "fta", "ftm",
    )}
    count_fields = {
        "fg2": ("fg2a", "fg2m"),
        "fg3": ("fg3a", "fg3m"),
        "fg_unknown": ("fg_unknown_a", "fg_unknown_m"),
        "ft": ("fta", "ftm"),
    }
    for event in iterator:
        status = _field(event, "status", "active")
        if not isinstance(status, str) or not status:
            raise ValueError("event status must be a nonempty string")
        if status == "deleted":
            continue
        event_type = _field(event, "type", "shot")
        if not isinstance(event_type, str) or not event_type:
            raise ValueError("event type must be a nonempty string")
        if event_type != "shot":
            continue
        shot_type = _field(event, "shot_type")
        if not isinstance(shot_type, str) or shot_type not in count_fields:
            raise ValueError(f"Unsupported active shot kind: {shot_type!r}")
        made = _field(event, "made")
        if not isinstance(made, bool):
            raise ValueError("Active shot made must be a bool")
        attempt_field, make_field = count_fields[shot_type]
        counts[attempt_field] += 1
        counts[make_field] += int(made)

    return summary_from_counts(counts)


def summary_from_counts(counts: Mapping[str, int]) -> PointSummary:
    """Recompute availability from additive counts, never nullable point totals."""
    pts_known = 2 * counts["fg2m"] + 3 * counts["fg3m"] + counts["ftm"]
    point_coverage: Coverage = "complete"
    if counts["fg_unknown_m"]:
        point_coverage = "partial" if pts_known else "unavailable"
    fg_value_coverage: Coverage = "complete"
    if counts["fg_unknown_a"]:
        fg_value_coverage = "partial" if counts["fg2a"] + counts["fg3a"] else "unavailable"
    return PointSummary(
        fg2a=counts["fg2a"], fg2m=counts["fg2m"],
        fg3a=counts["fg3a"], fg3m=counts["fg3m"],
        fg_unknown_a=counts["fg_unknown_a"], fg_unknown_m=counts["fg_unknown_m"],
        fta=counts["fta"], ftm=counts["ftm"],
        fga=counts["fg2a"] + counts["fg3a"] + counts["fg_unknown_a"],
        fgm=counts["fg2m"] + counts["fg3m"] + counts["fg_unknown_m"],
        pts_known=pts_known,
        pts=None if counts["fg_unknown_m"] else pts_known,
        point_coverage=point_coverage,
        fg_value_coverage=fg_value_coverage,
    )
