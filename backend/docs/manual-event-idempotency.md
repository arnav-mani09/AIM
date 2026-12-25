# Manual event request recovery

The following backend create bodies accept optional `client_request_id: UUID | null`:

- `POST /teams/{team_id}/games/{game_id}/possessions`
- `POST /teams/{team_id}/film/{upload_id}/events`
- `POST /teams/{team_id}/film/{upload_id}/plays`

`POST /teams/{team_id}/film/{upload_id}/events/swap-teams` accepts an optional
JSON object `{ "client_request_id": "<UUID>" }`. No body, JSON null, `{}`, and
`{ "client_request_id": null }` retain the legacy toggle on every call.
Invalid UUIDs return 422. Existing membership, resource ownership, player and
time validation still run, including on retries. Response models and status codes
are unchanged (201 for additions, 200 for swaps).

Keep a key for one intended action through uncertain responses. Matching retries
return the original row in its current state; swap retries return current event
data without toggling again. Reusing a key with a different validated payload
returns 409. Deleted addition targets (including soft-deleted events) return 409;
the ledger survives as a tombstone. A new UUID permits an intentional identical
addition or another swap. Omitting the key retains non-idempotent legacy behavior.
Defaults and explicit null/default values fingerprint identically; the key itself
is excluded. No frontend changes are included here.

## Exact ledger schema

Additive migration `0022`, parent `0021`, creates `manual_event_request`:

| Column | Type | Nullability / constraints |
| --- | --- | --- |
| created_by_id | Integer | NOT NULL, PK, FK user.id ON DELETE RESTRICT |
| team_id | Integer | NOT NULL, PK, FK team.id ON DELETE RESTRICT |
| resource_id | Integer | NOT NULL, PK; game ID for possession, upload ID otherwise |
| operation | String(32) | NOT NULL, PK |
| client_request_id | String(36) | NOT NULL, PK; canonical UUID |
| fingerprint | String(64) | NOT NULL; SHA-256 canonical validated JSON |
| possession_id | Integer | NULL, UNIQUE, FK possession.id ON DELETE SET NULL |
| event_id | Integer | NULL, UNIQUE, FK shot_event.id ON DELETE SET NULL |

The composite primary key is `(created_by_id, team_id, resource_id, operation,
client_request_id)`. Operations are `create_possession`, `add_film_shot`,
`add_film_play`, and `swap_event_teams`. Resource IDs deliberately have no foreign
key, preserving scope after resource deletion. Swap ledger rows have both target
columns null; their committed existence records the completed toggle.

Reservation flush and mutation commit share one transaction. A unique-key conflict
rolls back and reads the committed ledger result, following `film_segment_requests`.
Failures roll back both mutation and reservation. No process-local cache is used.

SQLite concurrency regressions do not prove production PostgreSQL behavior.
The intended production isolation is READ COMMITTED, as for the segment ledger;
transient database errors propagate and callers should retry the same key.

## Offline regression entry point

Run `tests.test_manual_event_requests` through unittest with the backend virtualenv.
Its `isolated_suite` wrapper launches sanitized subprocesses, disables dotenv reads
and network access, and uses temporary SQLite databases only. It does not invoke
Alembic migrations or require a live database.
