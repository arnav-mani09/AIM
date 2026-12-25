# Game creation request identity (local demo)

`POST /teams/{team_id}/games` accepts an optional UUID `client_request_id` alongside
`matchup`, `scheduled_at`, and optional `location`. Omitted or null keys retain
unconditional creation. UUIDs are normalized before storage. Membership and
authentication are required on every request, including replay.

Migration `0020` (parent `0019`) adds only `game_creation_request`:

| Column | SQL type | Constraint |
| --- | --- | --- |
| `created_by_id` | INTEGER | composite PK; FK `user.id`, DELETE RESTRICT |
| `team_id` | INTEGER | composite PK; FK `team.id`, DELETE RESTRICT |
| `client_request_id` | VARCHAR(36) | composite PK |
| `fingerprint` | VARCHAR(64) | NOT NULL |
| `game_id` | INTEGER | nullable, UNIQUE; FK `game.id`, DELETE SET NULL |

The key scope is `(created_by_id, team_id, client_request_id)`. A SHA-256 digest of
sorted, compact JSON of the validated create payload (excluding the key, including
default null location and JSON-formatted datetime) records the original intent.
The reservation and game are committed together. The unique primary key serializes
competing reservations; a losing insert rolls back and reads the committed winner.
Matching retries return the original game identity through the existing `GameRead`
contract with status 201, reflecting current game fields and team-local upload ID.
Payload mismatches return 409. Replay does not rerun upload matching. Existing
post-commit upload matching remains unchanged for first creation.

Deleting a game leaves a null `game_id` tombstone; replay returns 409 and requires a
new UUID instead of recreating it. Actor/team deletion is restricted while a request
record exists; no retention or key-reuse policy is introduced.

Synthetic checks: `cd backend && .venv/bin/python -m unittest tests.test_game_creation -v`.
The discovery wrapper uses `tests.isolated_suite`: sanitized subprocess environment,
dotenv reads disabled before application import, and guards for socket `connect`,
`connect_ex`, `create_connection`, `sendto`, and `getaddrinfo`. Tests use only temporary
SQLite files/in-memory databases, deterministic two-writer synchronization, and
PostgreSQL offline DDL rendering. No real database, migration CLI, deployment,
private environment, or network access is needed. Migration 0020 is authored only;
these checks do not establish PostgreSQL runtime behavior or production readiness.
