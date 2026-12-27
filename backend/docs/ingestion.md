# Optional possession CSV intake

Endpoint: `POST /api/v1/ingest/possessions?team_id=<id>`

This is an optional existing-data import, not a prerequisite for game-film
upload or automated analysis. Coaches do not need to prepare a CSV to use film.

Authentication and membership in the requested team are required. Because this
endpoint can create roster players, only team owners, coaches and admins may
use it, matching roster-edit permissions. Missing team context returns `422`;
members without roster permission and outsiders return `403`.

Multipart fields:
- `matchup`: nonblank, at most 200 characters.
- `scheduled_at`: ISO timestamp.
- `file`: UTF-8 CSV (an initial UTF-8 BOM is accepted), at most 5 MiB and
  10,000 nonblank event rows.

Required headers are `player`, `jersey`, `label`. Optional headers are `team`,
`outcome`, `start_second`, `end_second`. Duplicate/unsupported headers, malformed
CSV, differing column counts, empty files, and blank required values return
`422`. Names and jerseys use existing roster bounds (100 and 10 characters),
with surrounding whitespace removed. Jersey values remain strings, preserving
leading zeros. Labels and outcomes are limited to 2,000 characters each.

If a row supplies a nonblank `team`, it must match the requested team's name,
ignoring case and surrounding whitespace. Opponent/mixed-team exports are
rejected rather than silently credited to this team. No team is created from a
CSV cell. Team names alone never authorize an import.

Timestamp pairs are optional. When supplied, both must be finite nonnegative
whole seconds within a signed 32-bit integer, with end greater than start.
Integral decimal spellings such as `12.0` are accepted. Invalid timestamps no
longer silently disappear or truncate into a different interval.

## Persistence and safety

The upload filename is not used as a server path. The handler reads only the
bounded CSV payload and decodes it in memory; it does not write a named temporary
file. Framework multipart parsing/spooling can occur before this handler, so
this is not a proxy-level request-body or network-transfer limit.

The game and newly imported possessions belong to the requested team; possession
ownership is stored explicitly by revision `0023`, not inferred from CSV cells.
See `manual-possession-ownership.md` for rollout and legacy attribution limits.
Players are reused only within that
team by exact trimmed name and jersey; identical players on other teams are
never reused. A different player already using a jersey, or an ambiguous legacy
duplicate jersey, returns `409`. Roster conflicts and invalid rows leave no
partially created game, players, or possessions. After validating rows, imports
take the same team-row transaction lock as roster create/edit operations, then
reload current player fields before checking jerseys. Cooperating imports and
roster writes therefore serialize within the team. There is no database
uniqueness constraint: direct SQL and writers that bypass this lock remain
outside that guarantee. Live PostgreSQL concurrency remains unverified.

Each imported row is a confirmed `csv` possession with the importing user ID.
Labels/outcomes remain descriptive: this does not interpret arbitrary CSV
labels as made shots, point values, rebounds or assists. It is not a general
Hudl box-score parser. Existing automatic film matching runs only after all
rows pass, using the team-scoped unique-match policy; foreign film is not linked.
This does not repair historical imports or deduplicate repeated submissions.

## Offline verification

```sh
cd backend
.venv/bin/python -m unittest tests.test_ingestion tests.test_roster_concurrency tests.test_players -q
```

Tests use real JWT authentication, in-memory SQLite with `autoflush=False`,
and blocked network connections. They cover authorization, filename safety,
team/player ownership, successful linking, roster conflicts, all-or-nothing
validation, malformed input, timestamps, and byte/row limits. Deterministic
two-session SQLite tests cover import/create/edit races, matching import reuse,
conflicting import rollback, and cached player names after a roster rename.
No live migration,
storage operation or recognition-accuracy claim is part of this change.
