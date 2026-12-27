# Player identity and event publication boundaries

## Separate same-name roster players

The recorded-confirmed-events endpoint (`GET /api/v1/stats/game`) previously
counted player involvement by name. Two teammates sharing a name therefore
appeared as one player with combined counts. It now groups by the roster's
player ID and returns additive `player_id` and `jersey_number` fields alongside
the existing name, label and detail. Team totals, filtering, top-four selection
and the recorded-events-only scope remain unchanged. This is not automatic
video attribution, an individual full-game box score or a usage-rate estimate.

The regression creates two same-name teammates with two and one confirmed
events, plus excluded foreign-team and rejected events. Before the fix, it
returned one merged insight. Afterward it returns separate identities and counts.

## Reject player numbers that cannot be stored

Worker event validation previously accepted arbitrary-size integer
`player_number` values. A completed job containing `2**63` passed validation,
then failed while inserting into SQLite. The polling wrapper rolled back and
left the job marked running, so subsequent polls repeated the same failure.
PostgreSQL's mapped `Integer` column has the narrower signed 32-bit domain.

Worker payloads, manual shot creation and manual shot corrections now share the
signed 32-bit storage bound, `-2147483648` through `2147483647`. Worker inputs
remain strict integers; ordinary manual-input coercion is unchanged. Null remains
unknown. The range is a persistence requirement, not a basketball jersey-number
rule or evidence that any number belongs to a particular player.

An invalid completed result follows the existing terminal invalid-data path:
`events_status="error"`, a sanitized retry message and cleared job ID. Previously
saved event rows, metadata and artifact references remain intact. Polling the
terminal row does not collect the same completed job again. Direct batch loads
also validate before replacing drafts, and invalid manual requests return 422
before changing any event. No database migration or historical rewrite is needed.

## Offline verification

```sh
python3 tools/check_coach_demo.py
```

Focused suites are `test_legacy_stats`, `test_player_number_boundaries`,
`test_worker_event_results`, `test_shot_events` and
`test_manual_possession_ownership` under `backend/tests`. They use synthetic
SQLite and mocked workers; no footage, inference, live PostgreSQL or configured
storage is required. Boundary controls include signed storage endpoints, unknown
numbers, normal jersey numbers and a successful completed-job publication.

This fix handles the demonstrated invalid-number path; it is not a general
guarantee that every database or worker failure becomes terminal, nor a measured
basketball-accuracy improvement.
