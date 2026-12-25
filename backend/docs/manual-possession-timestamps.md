# Manual possession timestamp boundaries

Manual game possessions accept optional `video_start_second` and
`video_end_second`. Each supplied non-null value must be an actual JSON integer
between zero and 2,147,483,647 inclusive. Negative values, booleans, fractional
numbers, numeric strings and integer overflow return HTTP 422 before persistence.
When both endpoints are present, the end must be strictly after the start.

A timestamp may be omitted or null; a single start timestamp remains supported
for manually logged shots. These are game-level annotations, not a certified
range in any particular film: a game may have multiple films, so this validation
does not claim that an annotation falls within a selected film's duration.

PATCH validates supplied timestamps against retained endpoints before changing
any fields. Moving a range may require sending both endpoints together. Explicit
null clears an endpoint. Unrelated edits preserve legacy invalid timestamps;
an explicit timing correction must leave a valid optional range. This does not
rewrite historical data or change its team ownership.

Invalid additions do not consume `client_request_id`. Corrected values may use
that still-unused identity; once a save succeeds, ordinary fingerprint/replay
rules apply. Invalid edits leave labels and other fields unchanged.

## Offline regression coverage

```sh
cd backend
.venv/bin/python -m unittest tests.test_game_boundaries tests.test_clip_boundaries tests.test_ingestion
.venv/bin/python -m unittest tests.test_manual_event_requests
```

API regressions cover invalid types/bounds, equal/reversed ranges, partial edits
against retained endpoints, atomic movement/clearing, legacy retention/repair,
and unused request identities after validation failure. Tests use synthetic
SQLite state, not a live PostgreSQL database, real playback or basketball labels.
