"""Offline, source-bound event evaluation; no media, inference, or network IO."""

import argparse
import hashlib
import json
import math
import re
from pathlib import Path


KINDS = {"made_fg", "missed_fg", "made_ft", "missed_ft", "oreb", "dreb", "to", "ast", "stl"}
SHOT_VALUES = {"fg2": 2, "fg3": 3, "ft": 1, "fg_unknown": None}


def number(value, label):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{label} must be a finite nonnegative number")
    return float(value)


def text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return value


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def source_binding(document):
    source = document.get("source", {})
    if not isinstance(source, dict):
        raise ValueError("source must be an object")
    film_key = text(source.get("film_key"), "source.film_key")
    digest = source.get("recording_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("source.recording_sha256 must be a lowercase SHA-256")
    if "film_key" in document and document["film_key"] != film_key:
        raise ValueError("worker film_key disagrees with source binding")
    return {"film_key": film_key, "recording_sha256": digest}


def event_row(row, truth):
    if not isinstance(row, dict):
        raise ValueError("event must be an object")
    identity = text(row.get("id"), "event.id")
    if truth:
        text(row.get("reference_id"), "truth.reference_id")
    timestamp = number(row.get("recording_second" if truth else "t"), "event recording time")
    team = text(row.get("team"), "event.team")
    event_type = row.get("type")
    if event_type == "shot":
        if type(row.get("made")) is not bool or not isinstance(row.get("shot_type"), str) or row["shot_type"] not in SHOT_VALUES:
            raise ValueError("shot requires boolean made and worker shot_type")
        kind = ("made_" if row["made"] else "missed_") + ("ft" if row["shot_type"] == "ft" else "fg")
        points = SHOT_VALUES[row["shot_type"]]
    elif isinstance(event_type, str) and event_type in KINDS - {"made_fg", "missed_fg", "made_ft", "missed_ft"}:
        if row.get("shot_type") not in (None, "none") or (row.get("made") is not None and row["made"] is not False):
            raise ValueError("non-shot events cannot carry a shooting call")
        kind, points = event_type, None
    else:
        raise ValueError("unsupported event type")
    player = row.get("player_number")
    if not truth and type(player) is int and 0 <= player <= 2 ** 31 - 1:
        player = str(player)
    if player is not None and (not isinstance(player, str) or not re.fullmatch(r"[0-9]+", player)):
        raise ValueError("player_number must be null, an exact digit string, or a nonnegative worker int32 prediction")
    return {"id": identity, "time": timestamp, "team": team, "kind": kind,
            "points": points, "player": player}


def event_rows(document, truth):
    rows = document.get("events")
    if not isinstance(rows, list):
        raise ValueError("events must be a list")
    normalized = [event_row(row, truth) for row in rows]
    if len({row["id"] for row in normalized}) != len(normalized):
        raise ValueError("event ids must be unique within each input")
    identities = {(original["type"], row["time"], row["team"])
                  for original, row in zip(rows, normalized)}
    if len(identities) != len(normalized):
        raise ValueError("duplicate event identity: type, recording time and team must be unique")
    return sorted(normalized, key=lambda row: (row["time"], row["id"]))


def validate_scope(reference):
    scope = reference.get("scope")
    if not isinstance(scope, dict) or scope.get("kind") not in ("partial", "full_game"):
        raise ValueError("scope.kind must be partial or full_game")
    if type(scope.get("exhaustive")) is not bool:
        raise ValueError("scope.exhaustive must explicitly describe label completeness")
    kinds = scope.get("event_kinds")
    if not isinstance(kinds, list) or not kinds or any(not isinstance(kind, str) or kind not in KINDS for kind in kinds):
        raise ValueError("scope.event_kinds must list supported event kinds")
    intervals = scope.get("intervals")
    if not isinstance(intervals, list) or not intervals:
        raise ValueError("scope.intervals must list recording-time intervals")
    checked = []
    for interval in intervals:
        if not isinstance(interval, list) or len(interval) != 2:
            raise ValueError("each scope interval must be [start, end]")
        start, end = [number(value, "interval endpoint") for value in interval]
        if end < start or (checked and start <= checked[-1][1]):
            raise ValueError("scope intervals must be ordered, disjoint and non-reversed")
        checked.append((start, end))
    if scope["kind"] == "full_game":
        if not scope["exhaustive"] or len(checked) != 1:
            raise ValueError("full_game requires one exhaustive game interval")
        text(scope.get("completeness_evidence"), "scope.completeness_evidence")
        if scope.get("timeline_independently_confirmed") is not True:
            raise ValueError("full_game requires independently confirmed game boundaries")
    return scope, checked


def in_scope(event, scope, intervals):
    return event["kind"] in scope["event_kinds"] and any(
        start <= event["time"] <= end for start, end in intervals)


def match_events(truth, predictions, tolerance):
    adjacency = []
    prediction_degree = [0] * len(predictions)
    for expected in truth:
        candidates = [index for index, predicted in enumerate(predictions)
                      if expected["team"] == predicted["team"]
                      and expected["kind"] == predicted["kind"]
                      and expected.get("interval") == predicted.get("interval")
                      and abs(expected["time"] - predicted["time"]) <= tolerance]
        candidates.sort(key=lambda index: (abs(expected["time"] - predictions[index]["time"]),
                                           predictions[index]["time"], predictions[index]["id"]))
        adjacency.append(candidates)
        for index in candidates:
            prediction_degree[index] += 1
    owners = {}
    for root in range(len(truth)):
        queue, cursor, visited_truth, parents = [root], 0, {root}, {}
        free_prediction = None
        while cursor < len(queue) and free_prediction is None:
            expected_index = queue[cursor]
            cursor += 1
            for predicted_index in adjacency[expected_index]:
                if predicted_index in parents:
                    continue
                parents[predicted_index] = expected_index
                if predicted_index not in owners:
                    free_prediction = predicted_index
                    break
                owner = owners[predicted_index]
                if owner not in visited_truth:
                    visited_truth.add(owner)
                    queue.append(owner)
        if free_prediction is not None:
            reverse = {owner: predicted for predicted, owner in owners.items()}
            while True:
                owner = parents[free_prediction]
                previous = reverse.get(owner)
                owners[free_prediction] = owner
                if previous is None:
                    break
                free_prediction = previous
    pairs = sorted((owner, predicted) for predicted, owner in owners.items())
    ambiguous_truth = {index for index, candidates in enumerate(adjacency) if len(candidates) > 1}
    ambiguous_predictions = {index for index, degree in enumerate(prediction_degree) if degree > 1}
    changed = True
    while changed:
        changed = False
        for expected_index, candidates in enumerate(adjacency):
            if expected_index in ambiguous_truth or any(index in ambiguous_predictions for index in candidates):
                before = len(ambiguous_truth) + len(ambiguous_predictions)
                ambiguous_truth.add(expected_index)
                ambiguous_predictions.update(candidates)
                changed |= before != len(ambiguous_truth) + len(ambiguous_predictions)
    return pairs, adjacency, ambiguous_truth, ambiguous_predictions


def evaluate(reference, prediction, tolerance=1.0):
    """Evaluate exact-source recording labels, never unaligned official clocks."""
    tolerance = number(tolerance, "tolerance")
    if not isinstance(reference, dict) or not isinstance(prediction, dict):
        raise ValueError("both inputs must be JSON objects")
    if reference.get("recording_aligned") is not True:
        raise ValueError("reference must explicitly be recording_aligned: true")
    alignment = reference.get("alignment")
    if not isinstance(alignment, dict):
        raise ValueError("alignment method and evidence are required")
    for field in ("method", "evidence"):
        text(alignment.get(field), f"alignment.{field}")
    review = reference.get("review")
    if not isinstance(review, dict) or review.get("reviewer_type") not in ("human", "synthetic"):
        raise ValueError("reference requires human review, or explicitly synthetic test data")
    if review.get("independent_of_predictions") is not True:
        raise ValueError("reference review must be independent of predictions")
    for field in ("reviewer", "evidence"):
        text(review.get(field), f"review.{field}")
    game_id = text(reference.get("game_id"), "game_id")
    if prediction.get("game_id") != game_id:
        raise ValueError("game_id mismatch")
    source = source_binding(reference)
    if source_binding(prediction) != source:
        raise ValueError("recording source mismatch; proxy/original equivalence is not assumed")
    scope, intervals = validate_scope(reference)
    truth = event_rows(reference, True)
    all_predictions = event_rows(prediction, False)
    if any(not in_scope(row, scope, intervals) for row in truth):
        raise ValueError("truth event outside declared scope")
    predictions = [row for row in all_predictions if in_scope(row, scope, intervals)]
    for row in truth + predictions:
        row["interval"] = next(index for index, (start, end) in enumerate(intervals)
                               if start <= row["time"] <= end)
    pairs, adjacency, ambiguous_truth, ambiguous_predictions = match_events(truth, predictions, tolerance)
    safe_pairs = [(truth[expected], predictions[predicted]) for expected, predicted in pairs
                  if expected not in ambiguous_truth and predicted not in ambiguous_predictions]
    shots = [(expected, predicted) for expected, predicted in safe_pairs if expected["kind"].endswith(("_fg", "_ft"))]
    known_truth_shots = [(expected, predicted) for expected, predicted in shots if expected["points"] is not None]
    resolved_shots = [(expected, predicted) for expected, predicted in known_truth_shots if predicted["points"] is not None]
    point_correct = sum(expected["points"] == predicted["points"] for expected, predicted in resolved_shots)
    known_players = [(expected, predicted) for expected, predicted in safe_pairs if expected["player"] is not None]
    attributed = [(expected, predicted) for expected, predicted in known_players if predicted["player"] is not None]
    player_correct = sum(expected["player"] == predicted["player"] for expected, predicted in attributed)
    matched_truth = {expected for expected, predicted in pairs}
    matched_predictions = {predicted for expected, predicted in pairs}
    exhaustive = scope["exhaustive"]
    warnings = ["Development/exposed benchmark, not untouched-holdout accuracy.",
                "Source hashes and alignment/completeness evidence are asserted input provenance, not independently verified."]
    if scope["kind"] != "full_game":
        warnings.append("Partial reference: no full-game recall claim is permitted.")
    if not exhaustive:
        warnings.append("Non-exhaustive labels: unmatched predictions are unjudged; precision/recall are unavailable.")
    if ambiguous_truth:
        warnings.append("Candidate-conflict components are ambiguous; exclude them from attribute accuracy.")
    return {
        "schema_version": 1, "usage": "development_exposed", "game_id": game_id,
        "source": source, "alignment": alignment, "review": review,
        "synthetic": review["reviewer_type"] == "synthetic", "scope": scope, "tolerance_seconds": tolerance,
        "matching": "maximum_cardinality_bfs; truth (time,id); candidates (delta,time,id); inclusive tolerance",
        "detection": {
            "truth_events": len(truth), "predictions_in_scope": len(predictions),
            "predictions_outside_scope": len(all_predictions) - len(predictions), "matched": len(pairs),
            "missed_labels": len(truth) - len(pairs),
            "false_positives": len(predictions) - len(pairs) if exhaustive else None,
            "unjudged_predictions": 0 if exhaustive else len(predictions) - len(pairs),
            "precision": ratio(len(pairs), len(predictions)) if exhaustive else None,
            "recall": ratio(len(pairs), len(truth)) if exhaustive else None,
            "label_recovery": ratio(len(pairs), len(truth)),
            "full_game_recall": ratio(len(pairs), len(truth))
            if scope["kind"] == "full_game" and review["reviewer_type"] == "human" else None},
        "ambiguity": {"truth_ids": [truth[index]["id"] for index in sorted(ambiguous_truth)],
                      "prediction_ids": [predictions[index]["id"] for index in sorted(ambiguous_predictions)],
                      "matched_pairs_excluded_from_attributes": len(pairs) - len(safe_pairs)},
        "detection_by_kind": {
            kind: {"truth_events": sum(row["kind"] == kind for row in truth),
                   "predictions_in_scope": sum(row["kind"] == kind for row in predictions),
                   "matched": sum(truth[expected]["kind"] == kind for expected, predicted in pairs),
                   "precision": ratio(sum(truth[expected]["kind"] == kind for expected, predicted in pairs),
                                      sum(row["kind"] == kind for row in predictions)) if exhaustive else None,
                   "recall": ratio(sum(truth[expected]["kind"] == kind for expected, predicted in pairs),
                                   sum(row["kind"] == kind for row in truth)) if exhaustive else None}
            for kind in sorted(set(scope["event_kinds"]))},
        "point_value": {
            "unambiguous_matched_shots": len(shots), "known_truth_shots": len(known_truth_shots),
            "unknown_truth_shots": len(shots) - len(known_truth_shots),
            "prediction_unknown": sum(predicted["points"] is None for expected, predicted in shots),
            "prediction_unknown_rate": ratio(sum(predicted["points"] is None for expected, predicted in shots), len(shots)),
            "resolved": len(resolved_shots), "resolution_coverage": ratio(len(resolved_shots), len(known_truth_shots)),
            "correct": point_correct, "resolved_accuracy": ratio(point_correct, len(resolved_shots)),
            "correct_coverage": ratio(point_correct, len(known_truth_shots))},
        "player_attribution": {
            "unambiguous_matches": len(safe_pairs), "known_truth_players": len(known_players),
            "unknown_truth_players": len(safe_pairs) - len(known_players), "attributed": len(attributed),
            "coverage": ratio(len(attributed), len(known_players)), "correct": player_correct,
            "accuracy": ratio(player_correct, len(attributed)),
            "correct_coverage": ratio(player_correct, len(known_players))},
        "matches": [{"truth_id": truth[expected]["id"], "prediction_id": predictions[predicted]["id"],
                     "delta_seconds": abs(truth[expected]["time"] - predictions[predicted]["time"]),
                     "ambiguous": expected in ambiguous_truth} for expected, predicted in pairs],
        "candidates": {truth[index]["id"]: [predictions[candidate]["id"] for candidate in candidates]
                       for index, candidates in enumerate(adjacency)},
        "unmatched_truth_ids": [row["id"] for index, row in enumerate(truth) if index not in matched_truth],
        "unmatched_prediction_ids": [row["id"] for index, row in enumerate(predictions) if index not in matched_predictions],
        "warnings": warnings}


def example_inputs():
    source = {"film_key": "synthetic/example.mp4", "recording_sha256": "0" * 64}
    reference = {"game_id": "synthetic-development", "source": source,
                 "recording_aligned": True,
                 "alignment": {"method": "synthetic", "evidence": "Constructed recording seconds; no real film."},
                 "review": {"reviewer_type": "synthetic", "independent_of_predictions": True,
                            "reviewer": "fixture author", "evidence": "Constructed regression labels, not a game result."},
                 "scope": {"kind": "partial", "exhaustive": True,
                           "intervals": [[0, 30]], "event_kinds": ["made_fg"]},
                 "events": [{"id": "truth-1", "reference_id": "synthetic-row-1", "recording_second": 10,
                             "team": "valley", "type": "shot", "made": True,
                             "shot_type": "fg3", "player_number": "00"},
                            {"id": "truth-2", "reference_id": "synthetic-row-2", "recording_second": 20,
                             "team": "valley", "type": "shot", "made": True,
                             "shot_type": "fg2", "player_number": "12"}]}
    prediction = {"game_id": reference["game_id"], "source": source,
                  "events": [{"id": "prediction-1", "t": 10.25, "team": "valley", "type": "shot",
                              "made": True, "shot_type": "fg_unknown", "player_number": None},
                             {"id": "prediction-2", "t": 20.25, "team": "valley", "type": "shot",
                              "made": True, "shot_type": "fg3", "player_number": "12"}]}
    return reference, prediction


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, nargs="?")
    parser.add_argument("prediction", type=Path, nargs="?")
    parser.add_argument("--tolerance", type=float, default=1.0)
    parser.add_argument("--example", action="store_true", help="run synthetic built-in data")
    args = parser.parse_args(argv)
    try:
        if args.example:
            if args.reference or args.prediction:
                raise ValueError("--example cannot be combined with input paths")
            reference, prediction = example_inputs()
            report = evaluate(reference, prediction, args.tolerance)
        else:
            if not args.reference or not args.prediction:
                raise ValueError("provide reference and prediction JSON paths, or --example")
            raw_reference, raw_prediction = args.reference.read_bytes(), args.prediction.read_bytes()
            report = evaluate(json.loads(raw_reference), json.loads(raw_prediction), args.tolerance)
            report["input_sha256"] = {"reference": hashlib.sha256(raw_reference).hexdigest(),
                                      "prediction": hashlib.sha256(raw_prediction).hexdigest()}
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
