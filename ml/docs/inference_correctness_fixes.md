# Inference-to-event correctness fix: atomic shot classification

## Demonstrated defect

`worker/shot_events.py::build_events` calls
`ml/tools/three_point.py::classify`, which mutates labeled shots in place.
The classifier can update earlier shots before failing on a later takeoff,
frame-processing operation, or arc calculation. The worker's exception handler
removed only `points`, so the advertised fallback to two-point field goals
could retain a three-point zone, court coordinates, takeoff metadata, and an
overwritten shooter track from the failed classification pass. Those same
partially updated labeled shots were also passed to possession extraction.

Two regressions failed before the production fix:

- A fault-injected classifier wrote a complete three-point result and changed
  shooter track 7 to 99 before raising. The fallback event incorrectly retained
  track 99; its three-point geometry was not cleared either.
- The actual ML classifier labeled the first shot using its no-takeoff branch,
  then encountered an injected `OSError` while finding the next takeoff. The
  fallback event still published `arc_source: "no takeoff"` after its `points`
  had been discarded. Video capture and takeoff inputs are mocked; no real
  footage or network access is needed to exercise this partial-write behavior.

## Minimal fix and compatibility

Run classification on shallow copies of the labeled shot dictionaries and
publish those copies only after the call succeeds. The current classifier
assigns top-level fields rather than mutating nested source values, so copying
each dictionary isolates its writes without copying the detection document or
changing the classifier's API. If future classifiers mutate nested values,
this isolation contract must be revisited.

On failure, the existing two-point fallback, failure message, low shot-type
confidence, shot counts, free throws, and team scoring behavior remain intact,
but failed-pass identity and geometry cannot leak into events or possession
inputs. On success, points, court geometry, shooter updates, and the same
classified possession inputs are preserved. A third regression verifies this
successful path. No rule, threshold, tracker setting, or checkpoint changes.

## Validation

Before the fix, the three new tests produced two failures and one pass. After
the fix and downstream-input assertions, this offline compatibility command
passes **144 tests**:

```sh
ml/.venv/bin/python -m unittest \
  worker.test_shot_events worker.test_possession_events \
  ml.tools.test_makes ml.tools.test_rebounds ml.tools.test_assists \
  ml.tools.test_assist_identity ml.tools.test_full_game_eval -q
```

`git diff --check` also passes. The unreadable-film regression emits its expected
OpenCV diagnostic for `/no/such/film.mp4`.

## Explicit limits

This is failure-path output consistency, not an independently labeled accuracy
improvement. It does not establish the real-film frequency of classification
exceptions, correct existing false makes, validate shooter identity, resolve
track contamination, or prove complete observation coverage. It intentionally
preserves the existing all-field-goals-to-two fallback after a classification
exception rather than promoting partial results. Existing cached outputs are
not rewritten, cache versions are unchanged, and no cache freshness or source
provenance claim follows from this patch. Only shot-classification staging and
its worker regressions change; the other inspected runtime adapters remain
unchanged. No installs, paid calls, network calls, full-film inference, commits,
or deployments were performed.

## Follow-up: safe worker fallback diagnostics

Three regressions reproduced exception-payload disclosure in persisted event
metadata and the possession fallback log. Film readers can include a private
signed URL or local path in their exception message; truncating that message to
200 or 300 characters did not make it safe. The regressions use synthetic URLs
and paths only, not real credentials or network operations.

The shot-classification, possession-extraction and holder-film-read handlers now
report only a fixed stage description and exception class. They do not copy the
exception message. Existing fallback events, confidence reductions, null totals
for failed possession extraction and partial-color cleanup remain unchanged.
Successful outputs are unaffected; this is not an accuracy improvement. The
existing exact diagnostic assertions were updated to the safe stage/type form.

All three new regressions failed before the diagnostic changes. The combined
decoder/detector, shot, possession, holder-reader, make, rebound, assist,
assist-identity and full-game-evaluator suite now passes **178 tests**.

This is a boundary fix for these three worker handlers, not a repository-wide
redaction guarantee. Decoder-library stderr, research tools, service-level logs,
previously stored artifacts and external monitoring are not rewritten or audited
by this change. Existing cached results are not regenerated. No network,
inference, deployment or real-film access was used for this follow-up.
