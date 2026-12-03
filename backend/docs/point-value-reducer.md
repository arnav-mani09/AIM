# Point-value reducer foundation (not wired)

`app.services.point_values.point_summary(events)` is a pure, single-pass reducer
for an iterable of canonical shot dictionaries or attribute-based objects,
including ORM shot events. It returns a fresh dictionary and does not mutate
events, query a database, or depend on application configuration. No production
consumer, public schema, model, migration, worker, or API is wired to it yet.

## Required caller boundary

**Callers must canonicalize events before use.** This helper does not resolve
source provenance or interpret legacy source-null rows. It does not inspect
`original`, confidence, review status, upload diagnostics, or
`point_value_source` to infer a shot's value. Passing raw historical `fg2` rows
would treat those strings as canonical classified twos and is not a safe legacy
integration. See `ml/docs/unknown_point_value_contract.md` for the proposed
resolver and integration work, which remain outside this foundation.

Callers also select the team/player/film cohort before passing events. All
included teams are aggregated together; this function does not assign teams.
Only `shot_type` values `fg2`, `fg3`, `fg_unknown`, and `ft` are supported for
active shots, and `made` must be an actual Python `bool`. Missing/unsupported
kinds, missing outcomes, and non-boolean outcomes raise `ValueError`; there is
no fallback to two, truthiness conversion, or silently discarded invalid shot.
Absent `type` defaults to `shot`; absent `status` defaults to `active`.
Explicit type/status values must be nonempty strings, not null. Any status
other than `deleted` participates, including `draft`, `fixed`, and `confirmed`;
these do not certify value provenance. Deleted events and non-shot events are
ignored without validating their shot kind or outcome. An iterable is required.

## Output and arithmetic

All observed attempt/make counts are integers, including unknown-value baskets:

```text
fg2a, fg2m, fg3a, fg3m, fg_unknown_a, fg_unknown_m, fta, ftm
fga = fg2a + fg3a + fg_unknown_a
fgm = fg2m + fg3m + fg_unknown_m
pts_known = 2*fg2m + 3*fg3m + ftm
pts = pts_known if fg_unknown_m == 0 else None
```

`point_coverage` is `complete` when there are no unknown FG makes, `partial`
when unknown makes coexist with known made scoring events, and `unavailable`
when unknown makes exist with no known made scoring events. A zero known
contribution in the last case is not a final score.

`fg_value_coverage` concerns attempts, not makes: `complete` with no unknown
FG attempts, `partial` with both classified and unknown FG attempts, and
`unavailable` when all FG attempts are unknown. Free throws do not establish
classified FG evidence.

| Observed sample | pts_known | pts | point_coverage | fg_value_coverage |
| --- | --- | --- | --- | --- |
| Successful empty sample | 0 | 0 | complete | complete |
| Unknown FG miss | 0 | 0 | complete | unavailable |
| Unknown FG make | 0 | null | unavailable | unavailable |
| FT make + unknown FG make | 1 | null | partial | unavailable |
| FG2 make + unknown FG miss | 2 | 2 | complete | partial |
| FG3 make + unknown FG make | 3 | null | partial | partial |

An unknown miss preserves exact points; an unknown make prevents an exact
total. Deleting/restoring an unknown make removes/restores its contribution
and uncertainty. Counts and `pts_known` are additive across disjoint cohorts;
nullable `pts` and coverage labels must not be summed. Reduce the combined
canonical events to recompute aggregate coverage, rather than coalescing null
points to zero or averaging labels.

This is an **observed-event reducer, not extraction availability**. Empty input
returns zero points with complete value coverage. It cannot distinguish ready
empty extraction from pending/failed extraction or an absent film cohort.
Callers must retain extraction-status gating and ready-film cohort selection;
do not invoke it on absent data and present the result as a successful sample.
Neither coverage label certifies full-game completeness, accuracy, or truth.

## Synthetic validation

From `backend/`, use the existing environment:

```sh
.venv/bin/python -m unittest tests.test_point_values -v
```

Tests cover the audit truth table, canonical count identities, team-filtered
aggregation, deletion/restoration and non-shots, malformed inputs, generators,
dicts, and transient ORM objects. They require no film, inference, database
connection, network, installs, or deployment, and make no accuracy claim.

Composition tests also pass legacy fallback rows through the independent
`resolve_point_value` foundation before reduction. A fallback made FG remains
in FGA/FGM but prevents a final point total; an explicit same-value manual
selection restores that value without modifying `original`. An unresolved
miss does not invalidate known points. Together the reducer and provenance
suites pass 33 tests. Full backend discovery passes 453 tests with socket
connections forbidden. These are foundation tests, not production rollout:
existing worker emission and all public score consumers remain unchanged.
