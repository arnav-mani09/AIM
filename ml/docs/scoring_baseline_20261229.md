# Video-aware scoring development baseline — 2026-12-29

Used the existing Mitty v4 detector tracks and original tactical film with
`worker.shot_events.build_events(..., video=film, possession=False)`.
No new detector inference, training, cloud calls, or truth edits occurred.
Separate private outputs are in `ml/data/experiments/scoring-baseline-20261229-{a,b}`;
each run records source/track hashes and film size/mtime (not a full film hash).

## Measured results

Both runs yield Valley 39, opponent 56, versus supplied official totals 36–66.
Valley: 13/44 FG, 4/18 threes, 9/16 FT. Opponent: 19/49 FG,
9/24 threes, 9/12 FT. These are predictions, not corrected truth.
All 31 existing Mitty development FG-value labels match exactly one event
under the labels' existing one-decimal timestamp convention: 30 agree,
one disagrees (3784.9, labeled two, predicted three), zero unknown.
Subsequent visual inspection found a corner attempt followed by a separate
putback. Association of the stored two-point label to the physical attempt
is unresolved; the disagreement is not a certified geometry error. See
`mitty_point_error_3784_20261229.md`. Neither the original label nor predictions
were rewritten to improve this comparison.
This evaluates classification on those labeled detected attempts only—not
shot recall, make detection, identity, complete box scores, or unseen accuracy.
Earlier historical cache results are not a comparable current-pipeline baseline.

## Release continuity correction

`release_holder` previously accepted two player/ball overlaps separated by
missing sampled frames as consecutive possession evidence. It now requires
adjacent backward frame indices, matching `frame_at` indexing. Gaps and
duplicate-frame observations cannot establish possession; valid adjacent
observations after a gap can still establish it.

Run `ml/.venv/bin/python -m unittest ml.tools.test_release_continuity
ml.tools.test_point_geometry_integrity -q` (36 tests).
The correction does not change either team's score or the 30/31 label result.
Some geometry/confidence outputs differ between the two video runs; these
differences are not evidence of improved accuracy or independently isolated
effects of the continuity change.

## Next accuracy work

Resolve the 3784.9 label/attempt association and the demonstrated missed putback
described in the linked investigation. Build timestamped missed/extra-made-shot
evidence rather than adjust thresholds
to force aggregate agreement. Player numbers remain unavailable in published
worker shots. Possessions were not recomputed here; no rebound/turnover gain is
claimed. Mitty is exposed development data, not an untouched test game.
