"""Read-only point-value provenance projection for persisted and transported shots."""

from math import isfinite


_MISSING = object()
_KINDS = ("fg2", "fg3", "fg_unknown", "ft")
_SOURCES = ("model", "manual", "legacy_unresolved")


def _read(event, name):
    if isinstance(event, dict):
        return event.get(name, _MISSING)
    value = getattr(event, name, _MISSING)
    attributes = getattr(event, "__dict__", None)
    if value is None and attributes is not None and name not in attributes:
        return _MISSING
    return value


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def _recognized_two(original):
    version = original.get("version")
    if type(version) is not int or version not in (2, 3, 4):
        return False
    parts, detail = original.get("parts"), original.get("detail")
    if not isinstance(parts, dict) or not isinstance(detail, dict):
        return False
    certainty = parts.get("shot_type")
    if not _number(certainty) or not 0.55 <= certainty <= 0.95:
        return False
    source, margin = detail.get("arc_source"), detail.get("margin", _MISSING)
    if source in ("no takeoff", "behind basket"):
        return margin is None and certainty == 0.6
    if source not in ("own frame", "game average") or not _number(margin):
        return False
    if margin > 0.5:
        return False
    expected = 0.55 + 0.4 * min(1.0, abs(margin) / 3.0)
    if source == "game average":
        expected = min(expected, 0.85)
    return certainty == round(expected, 2)


def resolve_point_value(event) -> dict:
    """Resolve a dict or ShotEvent without mutating its immutable original call.

    Missing legacy evidence becomes unknown; unsupported current enums and
    malformed legacy original calls raise ValueError. See the companion doc.
    """
    kind = _read(event, "shot_type")
    source = _read(event, "point_value_source")
    if kind not in _KINDS:
        raise ValueError("Unsupported shot_type")
    if source is not _MISSING and source is not None:
        if source not in _SOURCES:
            raise ValueError("Unsupported point_value_source")
        if source == "legacy_unresolved" and kind != "ft":
            kind = "fg_unknown"
        return {"shot_type": kind, "point_value_source": source}

    original = _read(event, "original")
    if original is None:
        source = "manual"
    else:
        original_kind = _MISSING
        if original is not _MISSING:
            if not isinstance(original, dict):
                raise ValueError("Legacy original must be a dict or null")
            original_kind = original.get("shot_type", _MISSING)
            if original_kind is not _MISSING and original_kind is not None and original_kind not in _KINDS:
                raise ValueError("Unsupported original shot_type")
        if original_kind in _KINDS and original_kind != kind:
            source = "manual"
        elif kind in ("ft", "fg3"):
            source = "model"
        elif kind == "fg2" and original_kind == "fg2" and _recognized_two(original):
            source = "model"
        else:
            kind, source = "fg_unknown", "legacy_unresolved"
    return {"shot_type": kind, "point_value_source": source}


def canonical_shot(event) -> dict:
    """Project value evidence without changing a row or its immutable original."""
    fields = ("type", "status", "made", "team", "t", "player_number", "x", "y")
    result = {name: value for name in fields if (value := _read(event, name)) is not _MISSING}
    original = _read(event, "original")
    detail = original.get("detail") if isinstance(original, dict) else None
    if isinstance(detail, dict):
        result.setdefault("x", detail.get("court_x"))
        result.setdefault("y", detail.get("court_y"))
    result.update(resolve_point_value(event))
    return result
