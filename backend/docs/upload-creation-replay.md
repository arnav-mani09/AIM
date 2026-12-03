# Film upload creation replay

`POST /api/v1/teams/{team_id}/film/uploads` accepts an optional UUID
`client_request_id`. A caller should generate it once for a creation attempt and
reuse both the ID and the creation payload when retrying a lost response. A new
intentional upload should use a new ID. Missing or null IDs keep legacy behavior:
each request creates a new upload. Malformed UUIDs return 422 before storage is
called.

## Contract and implementation

- Membership authorization still runs on every request, including replay. An
  explicit `game_id` must still belong to the requested team, including on replay.
- Keyed creation first executes an atomic `UPDATE team SET name=team.name`
  scoped to the team. No team field value is changed. The database transaction
  holds this write lock through lookup, provider creation, and commit. Distinct
  keyed creations for the same team also serialize; provider latency can extend
  contention. This is not an in-process lock or `SELECT FOR UPDATE` emulation.
- Lookup requires team ID, authenticated uploader ID, and the request UUID in
  `film_upload_request`. Revision `0017` adds this durable table with a scoped
  primary key and unique live upload reference. Existing keyed rows can be
  lazily bound from `events_info.film_upload_request.id`. Another user or team
  can independently use the same request ID. All keyed creators use this
  serialized path; see `upload-replay-tombstones.md` for rollout requirements.
- New keyed rows reserve the following internal JSON metadata:

  ```json
  {"film_upload_request": {"id": "canonical UUID string", "sha256": "hex digest"}}
  ```

  The digest is SHA-256 over UTF-8 JSON of the **full validated creation payload**
  excluding `client_request_id`, with keys sorted, compact separators, ASCII
  escaping, and defaults/nulls included. Object key order, omitted optional
  defaults versus explicit nulls, and UUID letter case do not change identity.
  Every validated creation field, including filename, game ID, notes, and jersey
  colors, participates. This is a request fingerprint, **not a film-content
  hash** or content deduplication mechanism. A future payload schema/default
  change must consider compatibility with existing fingerprints.
- A matching ID and fingerprint returns the existing `FilmUploadStarted` with
  HTTP 201, current database upload status, and normal part size/count. It does
  not create storage, refresh worker jobs, restart processing, or revert status.
  The ORM lookup refreshes cached state. A conflicting valid payload returns 409
  without another storage call or upload row. Normal validation and explicit
  foreign-game checks can reject requests before fingerprint comparison.
- Replay works while uploading and after completion/processing. Returning an
  existing ready/error/processing upload does not mean that multipart storage is
  still available for part signing. Consumers must respect the returned status.
- `shot_events.load_events` preserves the server-reserved intake metadata during
  normal draft replacement and reviewed/swapped reruns. Worker metadata cannot
  supply or replace that reserved field. Existing public response schemas do not
  include the intake metadata.

## Boundaries and failure modes

This is bounded replay safety for a committed live upload or retained deletion
tombstone, not exactly-once storage creation across database/provider boundaries.

- If the database commit succeeds but response assembly/transmission fails, a
  subsequent matching request finds that committed row and does not call the
  multipart provider again.
- If storage succeeds but the process crashes or the database transaction fails
  **before commit**, no durable replay record exists. Retrying may create another
  multipart upload. The first may be orphaned. The failure test deliberately
  demonstrates two provider calls but only one committed row after retry. An
  ambiguous provider failure can have the same limitation. There is no distributed
  transaction or exactly-once storage guarantee.
- A lock timeout/transaction error can fail the request before provider creation;
  the session must be rolled back/closed and a later retry can succeed. No custom
  transaction retry loop or database-error-to-HTTP mapping is added. Session
  cleanup releases the lock on replay, conflict, and errors; callers invoking the
  handler directly must manage their session normally.
- Application abort/deletion now retains a matching keyed request as a durable
  tombstone and rejects later recreation. Previously deleted or malformed legacy
  identities cannot be reconstructed. See `upload-replay-tombstones.md` for
  retention, FK restrictions and out-of-band writer limitations.
- The tests use local SQLite only: separate sessions/connections, a temporary
  file, ordinary SQLAlchemy transactions, a preexisting read, and synchronized
  overlapping requests. They prove one committed row and one mocked provider
  call for both matching and conflicting concurrent requests in that setup.
  SQLite lock exhaustion is also covered. Explicit preexisting read snapshots,
  nondefault isolation modes, and database-specific serialization failures may
  fail rather than transparently replay. This is **not a live PostgreSQL
  guarantee**; no live PostgreSQL tests or database operations were performed.

## Offline verification

Before implementation, `test_lost_creation_response_replays_committed_row`
failed because identical retries returned different upload IDs (1 and 2);
the keyless compatibility test passed. Storage was mocked and socket connections
were forbidden. After implementation, creation tests cover replay before/after
completion, all creation-field conflicts, authorization, explicit foreign games,
user/team scope, UUID validation/canonicalization, legacy clients, current ORM
state, reserved metadata, two-session contention, and transaction failure limits.

Validation results: 21 creation tests, 115 focused film/events/game-matching
tests, and all 336 backend tests passed. The broad run used the process-wide
socket guard below. `git diff --check` also passed.

From `backend/`:

```sh
.venv/bin/python -m unittest tests.test_film_upload_creation -v
.venv/bin/python -m unittest tests.test_film_upload_creation tests.test_film_upload tests.test_film_delete tests.test_shot_events tests.test_worker_event_results tests.test_game_matching -q
```

The broader backend suite can be run offline with a process-wide socket guard:

```sh
DATABASE_URL=sqlite:// SENTRY_DSN= AWS_EC2_METADATA_DISABLED=true .venv/bin/python - <<'PY'
import unittest
from unittest.mock import patch

with patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden")):
    suite = unittest.defaultTestLoader.discover("tests")
    result = unittest.TextTestRunner(verbosity=1).run(suite)
raise SystemExit(not result.wasSuccessful())
PY
```

No real uploads, paid inference, dependency installs, deployments, migrations,
commits, or pushes are needed for these checks.
