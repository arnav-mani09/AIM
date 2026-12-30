# Recording-aligned worker event accuracy (development only)

`ml/tools/event_accuracy.py` is a standard-library-only, read-only offline
benchmark. It consumes two local JSON snapshots and prints a deterministic JSON
report. It does not open a recording, decode frames, run inference, access the
network, edit labels, or calculate an adjustment to force a final score.

## Complement, not replacement

- `full_game_eval.py` already supports source-timeline review intervals, human
  adjudication, held-out roles, and review-burden accounting. Continue using its
  review/template workflow; this tool does not replace it or certify its data.
- This smaller benchmark consumes worker-native shot types, including
  `fg_unknown`, and separates unknown-value coverage from accuracy on resolved
  calls. It also separates player coverage from accuracy, and reports candidate
  conflicts instead of selecting an apparently accurate attribution from a tie.
- Unlike `full_game_eval.py`, this tool accepts no held-out claim. All reports
  are development/exposed, with no coach-time or release-readiness claim.
- The 2026-12-29 scoring baseline's 30/31 FG-value result is conditional on 31
  already-labeled detected attempts. It is **not** detection precision, make
  recall, player attribution, or complete-game event accuracy. No existing
  artifacts are converted or rescored by the example below.
- `scoring_reference.py` / `sidearm_reference.py` preserve official raw game
  clocks, repeated same-clock events, inherited clocks, and source row identity.
  Their unaligned official output is deliberately rejected here. Official
  scoring reconciliation is not recording alignment or verified event truth.
  Model-assisted opening brackets (including first12/68 references) are not
  approved labels and must not be relabeled as independent human truth.

## Run the synthetic example

From the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 ml/tools/event_accuracy.py --example
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest ml.tools.test_event_accuracy -v
```

The built-in example has two exhaustive **synthetic**, partial-window made-FG
labels. Both predictions match within 0.25 seconds. One value is unknown; the
other predicts three instead of two. Only the second player is attributed.
Expected results:

| Metric | Result |
| --- | --- |
| Scoped detection precision / recall | 1.0 / 1.0 |
| Full-game recall | `null` |
| Unknown predicted value rate | 0.5 |
| Point-value resolution coverage | 0.5 |
| Resolved point-value accuracy | 0.0 |
| Player attribution coverage / accuracy | 0.5 / 1.0 |

These are software demonstrations, **not measured basketball accuracy**.

For real, independently reviewed input snapshots:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 ml/tools/event_accuracy.py \
  /absolute/path/aligned-reference.json \
  /absolute/path/bound-worker-events.json --tolerance 1.0
```

The program writes only stdout. If saving stdout, choose a fresh private report
path; do not overwrite original artifacts. File-mode reports include SHA-256 of
the exact input bytes. No generated timestamp or absolute input path affects
reproducibility. Example mode uses visibly synthetic source metadata.

## Input contract

Use `example_inputs()` in the module as a complete runnable schema example.
Both documents are JSON objects with:

- `game_id`: identical nonempty game identifier.
- `source.film_key`: identical exact recording storage key.
- `source.recording_sha256`: identical lowercase 64-character SHA-256 of that
  exact recording, supplied from independently established source provenance.
- `events`: a list of rows, each with a stable unique string `id`. An existing
  worker row can be copied unchanged and assigned a separate benchmark ID.
  Inputs are never mutated. IDs need not be shared between truth and prediction.

Copy worker results into a separate wrapper adding game/source metadata; do not
edit original worker artifacts. A preserved top-level worker `film_key`, if
present, must agree with `source.film_key` (including rejecting null). Missing
worker hashes are not evidence of identity: obtain provenance separately before
wrapping. A proxy and original are **not** assumed equivalent, even when their
names look related. Do not substitute an official HTML hash for a film hash.
Matching hashes are asserted provenance; this tool does not read or hash film.

Reference-only required fields:

- `recording_aligned: true`.
- `alignment: {"method": "...", "evidence": "..."}` describing independently
  established recording-time alignment, not subtraction of a raw official clock.
- `review: {"reviewer_type": "human", "independent_of_predictions": true,
  "reviewer": "...", "evidence": "..."}`. Human source review must be independent
  of evaluated predictions. Model/unknown reviewers or prediction-dependent
  review fail closed. `reviewer_type: "synthetic"` is only for constructed tests;
  it visibly marks the report and cannot yield full-game recall.
- `scope.kind`: `partial` or `full_game`.
- `scope.exhaustive`: explicit boolean declaring **all** events of the selected
  kinds, for both source teams, have been reviewed in the listed intervals.
- `scope.event_kinds`: a nonempty list drawn from `made_fg`, `missed_fg`,
  `made_ft`, `missed_ft`, `oreb`, `dreb`, `to`, `ast`, `stl`.
- `scope.intervals`: ordered, disjoint, inclusive recording-second `[start,end]`
  ranges. Touching/overlapping ranges are rejected; combine them if one scope.
  Truth outside this time/kind scope fails. Predictions outside it are counted
  separately, never called false positives.
- `full_game` additionally requires one exhaustive game interval,
  `scope.timeline_independently_confirmed: true`, and nonempty
  `scope.completeness_evidence`. These assertions must document reviewed game
  boundaries and completeness, not merely the range of available labels.

Event rows:

- Distinct row IDs cannot duplicate the same `(type, recording time, team)`
  identity, matching the worker publication constraint. Conflicting shot
  outcomes/values at that exact identity also fail rather than inflating matches.
  Opposing teams, different event types and adjacent unrounded times remain
  distinct. Same-clock official free throws require their separate aligned
  recording times, not identical copied official-clock timestamps.

- Truth uses finite nonnegative `recording_second` and a nonempty `reference_id`
  linking to the official row or independent annotation ledger. Official row IDs
  should retain source-snapshot provenance; `alignment.evidence` should point to
  the separate alignment/review record. Prediction uses worker `t`, in seconds
  on precisely the same recording timeline. Raw `clock` cannot substitute.
- `team` is an exact nonempty team key, e.g. worker `valley` / `opponent`.
  Establish and document the official-to-worker team mapping before evaluation;
  no fuzzy name matching, automatic side swap, or jersey-color inference occurs.
- `type: "shot"` requires boolean `made` and `shot_type` of `fg2`, `fg3`,
  `fg_unknown`, or `ft`. Other supported worker types are exactly `oreb`, `dreb`,
  `to`, `ast`, and `stl`, matching `worker/possession_events.py` and
  `backend/app/schemas/worker_events.py`. Offensive and defensive rebounds remain
  distinct detection kinds; no `reb`/`tov` aliases or fouls are supported.
  Non-shots cannot carry a shooting call. This is evaluation of **emitted rows**,
  not raw internal track shots
  or UI edits/deletions. Confidence thresholds and hidden-type inclusion must be
  fixed before exporting and explicitly represented by `event_kinds`.
- Truth `player_number` is null (unknown) or an exact digit string. `00`, `0`,
  `05`, and `5` remain distinct. Predictions additionally accept nonnegative
  integer jerseys up to `2**31 - 1`, matching the usable nonnegative subset of
  backend `StoredPlayerNumber` (a strict signed int32). These are converted to
  their canonical decimal string **only in the evaluator's private normalized
  row**, so worker integer `23` matches truth `"23"`; original inputs remain
  untouched. Booleans, floats, negative numbers, and int32 overflow are rejected.
  Integer `0` cannot establish `"00"`; integer `5` cannot establish `"05"`.
  Exact prediction strings preserve leading zeros; no missing zero is fabricated.
  Names and guessed identity mappings are rejected. Matching occurs within the
  exact team; no cross-team identity comparison is made.

## Matching and denominators

Candidate edges require the **same scope interval**, exact team, compatible
kind, and `abs(recording_second - t) <= tolerance`. Tolerance is finite,
nonnegative, defaults to 1 second, and does not round observation times or bridge
review gaps. FG2/FG3/unknown are compatible **for detection**; FT versus FG and
made versus missed are distinct kinds. Neither points nor player identity can
improve the chosen match. Thus an event outcome error can be a false positive
and a miss when both kinds are in scope; a missed-shot prediction is outside a
made-only target scope but cannot recover its made label.

The bipartite matcher uses deterministic breadth-first augmenting paths to find
maximum cardinality. Truth is ordered by `(time,id)`; each candidate list by
`(absolute_delta,time,id)`. Each event is used at most once. This is not a
minimum-total-time matching. Reordering rows with stable IDs cannot change the
result. Candidate IDs, matched IDs, deltas, and unmatched IDs remain auditable.

Any node with multiple candidates makes its whole connected candidate component
**conservatively ambiguous**. This includes conflicts that happen to admit a
unique maximum matching: candidate uncertainty is not erased by an optimizer.
The report still exposes possible detection cardinality but excludes every
matched pair in such components from point/player metrics. High tolerance can
therefore inflate possible detection recall; inspect ambiguity and candidates,
choose tolerance before scoring, and do not describe cardinality as verified
physical correspondence. Narrowing tolerance after viewing predictions is not
an independent accuracy experiment.

- Exhaustive scope: precision = matches / in-scope predictions; recall = matches
  / in-scope truth. Per-kind results are also included. Counts with no denominator
  return `null`, not 1 or 0.
- Non-exhaustive labels: precision, recall, and false-positive count are `null`.
  Unmatched predictions are unjudged; `label_recovery` is only matches / supplied
  labels. It is not population recall.
- Partial scope: `full_game_recall` is always `null`, even if every supplied label
  matches. Full-game recall additionally requires human review and the full-game
  assertions above, and applies only to explicitly selected event kinds.
- Point metrics use unambiguous matched shot pairs. Unknown predicted-value rate
  is unknown predicted values / all such pairs. Resolution coverage uses pairs
  with known truth values: resolved predictions / known truth pairs. Resolved
  accuracy is correct / resolved pairs. Unknown truth cannot establish correctness;
  unknown predictions never count as correct. `correct_coverage` exposes the
  correct fraction including abstentions in the known-truth denominator.
- These are **shot-value classification** metrics (FT=1, FG2=2, FG3=3), not
  awarded-point sums; a missed FG may still have a known attempted value. Make
  correctness is represented by detection kind, not assigned zero-point equality.
- Player coverage = attributed predictions / unambiguous matches with known
  truth player. Accuracy = correct exact jersey / attributed comparisons in that
  known-truth subset. Unknown truth players are separately counted and excluded;
  unknown predictions never count as correct. Correct coverage includes missing
  attributions as failures to cover, rather than disguising them as accuracy.
- Attribute metrics are conditional on detected, unambiguous events. Missed truth
  is visible in detection metrics but is not silently included as an attribute
  comparison. Always report coverage and detection beside resolved accuracy.

No equality of game totals is treated as event accuracy. Wrong two/three calls
can cancel in aggregate while every matched classification is wrong.

## Validation and limits

The new suite has **33 synthetic tests**: CLI/file hashes/read-only behavior,
unknown and incorrect values, missing/unknown players, leading-zero jerseys,
equal aggregate cancellation, precision/recall, partial/non-exhaustive scopes,
out-of-scope predictions, exact tolerance/subsecond times, team/outcome/FT
compatibility, review-gap isolation, duplicate/same-clock events, deterministic
ties, non-greedy maximum matching checked against brute-force tiny graphs,
provenance/unaligned/model-assisted rejection, malformed data, empty complete
negatives, full-game guards, and non-shot denominators. Worker-shaped controls
cover all five actual non-shot types, distinct offensive/defensive rebounds,
integer-jersey compatibility without leading-zero fabrication, int32 bounds,
invalid aliases/shooting calls, and unchanged input documents.

Parent verification additionally reproduced three failures for duplicated
semantic identities under different row IDs. Exact duplicates and conflicting
shot outcomes now fail closed; nearby extra predictions remain evaluated as
potential false positives instead of being discarded. Same official clocks
remain supported with distinct recording times.

All 33 passed with the command above during implementation. The complementary
regression run also passed **58 tests** (33 new + 25 existing):

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest \
  ml.tools.test_event_accuracy ml.tools.test_full_game_eval -v
```

`git diff --check` passed. Synthetic success
proves evaluator behavior only. No approved real recording-aligned truth was
created or claimed, no real game accuracy was measured, and no inference,
network, film decoding, original-artifact mutation, paid run, or commit occurred.
Alignment, team mapping, provenance, independent review, and completeness remain
human responsibilities; nonempty evidence strings cannot certify their content.
The all-pairs candidate construction targets modest offline development games,
not unbounded service requests. Review burden and coach usability remain outside
this tool's scope.
