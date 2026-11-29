# Legacy game stats: recorded data, not invented full-game metrics

`GET /api/v1/stats/game?team_id=<id>&matchup=<optional exact matchup>` requires
authentication and membership in the requested team. `team_id` is now required;
omitting it returns `422`. Nonmembers return `403`. The selected game must
involve that team as home or away, including when an exact matchup is supplied.
An unavailable game returns `404`. Latest-game selection is ordered by schedule
and ID, never across all customers' games.

The response retains the legacy summary/insight structure and adds explicit
sample context:

- `game_id`, `team_id`
- `scope: "recorded_confirmed_events"`
- `recorded_event_count`, `recorded_shot_attempts`

Only player-attributed, confirmed events for that team and game contribute.
Pending/rejected, opponent, unassigned and other-game events do not contribute.
This follows the existing legacy shot-chart confirmation scope; it does not
add a confirmation step to film intake or gate the film-derived dashboard.
The dedicated film/season insights APIs remain unchanged.

## Summary semantics

The previous `55.0` eFG, `12.5` turnover rate, and event-count-times-two offensive
rating were placeholders, not measured statistics. They are no longer returned.

- `effective_fg` is `100 * (made FG + 0.5 * made 3PT) / recorded FGA`, rounded
  to one decimal, **on this recorded confirmed sample only**. It is null when no
  shot outcome is recorded, or when any recorded shot has an unsupported/unknown
  point value rather than a known 2 or 3. All observed misses return true zero.
- `offensive_rating` and `turnover_rate` remain null: these records provide no
  verified possession denominator or complete-game coverage.
- `possession` is empty. A share of manually entered events is not full-game
  possession share; an empty game must not show an invented 100% unassigned share.
- Insights describe counts of recorded events, not high usage or player quality.

Nulls and sample counts are part of the API contract. Consumers must not render
null rates as zero or describe this sample as full-game statistics. The public
landing page uses explicitly labeled sample data; it is not an authenticated
consumer of this endpoint. Existing API consumers must supply `team_id` and
handle nullable summary fields. No schema migration is needed.

## Offline verification

```sh
cd backend
.venv/bin/python -m unittest tests.test_legacy_stats -q
```

Tests use real JWT and membership checks with in-memory SQLite and blocked
network connections. They cover foreign-game access, latest selection, required
team context, empty samples, observed zero, the measured eFG formula, unknown
point values, opponent/pending/rejected exclusions, and away participation.
This does not establish complete possession coverage, recognition accuracy,
live deployment state, or release readiness.
