# Durable film-upload replay tombstones

## Scope and HTTP contract

Keyed `POST /api/v1/teams/{team_id}/film/uploads` now retains its replay identity
after cancellation or normal film deletion. This extends the still-present-row
behavior described in `upload-creation-replay.md`; that document's statements
about deletion removing replay protection and needing no migration no longer
describe this milestone.

The identity remains the canonical `client_request_id` UUID scoped to **team ID
and authenticated uploader ID**. The SHA-256 fingerprint remains the full
validated creation payload, excluding `client_request_id`, with exactly the
existing JSON normalization. It is not a content hash. Requests without a key
(including explicit null) retain their existing behavior and create no replay
identity. No historical UUIDs are fabricated.

After a successful abort or normal film deletion, an otherwise valid matching
key **and matching fingerprint** returns HTTP 409 with exactly:

```json
{"detail":"This film upload request was cancelled or deleted. Start a new upload to send this film again."}
```

A mismatched fingerprint retains the existing HTTP 409 detail:

```json
{"detail":"client_request_id was already used for a different film upload"}
```

Fingerprint comparison precedes tombstone handling. Neither replay conflict
creates storage, calls a storage provider, cancels jobs, or dispatches processing.
No upload ID or other new API response field is exposed. A new independent UUID
can start a new upload normally. Client recovery must not silently rotate the
key and resubmit cancelled bytes; sending the film again is a new user action.

Matching live-row replay still returns HTTP 201, the committed upload's current
state, and normal part sizing, without storage creation or worker dispatch.
Existing request validation, team membership, and explicit game authorization
checks still run; a validation/authorization error can precede replay lookup.
Another user or team can independently use the same UUID without seeing this
scope's live row or tombstone. Team-authorized deletion records the original
uploader's scope, not the deleting member's identity. Reserved
`events_info.film_upload_request` metadata handling is unchanged.

## Database representation and migration

- Model: `app.models.film_upload_request.FilmUploadRequest`, registered in
  `app.models`.
- Table: `film_upload_request`.
- Service: `app.services.film_upload_requests`.
- Migration: `backend/alembic/versions/0017_film_upload_requests.py`, revision
  **0017**, parent **0016**. The local source migration head is **0017**, not 0016.

The table has a composite primary key on `team_id`, `uploaded_by_id`, and
`client_request_id`, plus a non-null `fingerprint` and a nullable, unique
`upload_id`. A non-null upload reference denotes a live binding; null is a
permanently consumed request identity. Multiple null upload references are
allowed, so all historical tombstones remain independent.

The upload foreign key uses `ON DELETE SET NULL`, never cascade-delete. Both
routes explicitly null and flush the reference before deleting the upload, in
the same transaction; they do not rely on a database's optional FK enforcement
to retain the tombstone. With foreign keys enabled, direct deletion of an
already-bound upload also nulls its reference. Upload ID reuse cannot reconnect
that tombstone to another film. Team/user foreign keys use `ON DELETE RESTRICT`:
principal deletion cannot silently erase replay protection. A future team/user
deletion feature must deliberately address these retained identities; it cannot
simply cascade them away while promising late-replay protection.

There is no cleanup endpoint, time expiry, or automated tombstone deletion.
Retention grows by one small record per distinct committed keyed upload. Purging
records or downgrading the migration deliberately loses this protection.

**Release requirement:** provision revision 0017 before running this backend.
Existing database revision 0016 is insufficient; new keyed creation and both
deletion routes access the new table. Coordinate cutover so old backend workers
cannot keep accepting/deleting keyed uploads without maintaining identities.
Schema presence alone does not make mixed old/new writers safe. No live
migration, database inspection, deployment, or release-readiness assertion was
performed for this implementation. Runtime readiness and the offline preflight
now include the replay table and revision `0017`; they do not prove live
schema constraints or deployment.

## Older rows and transactions

The migration creates an empty table; it neither rewrites historical uploads
nor fabricates keys for old keyless rows. For an older keyed upload whose
reserved JSON UUID and fingerprint still exist:

- A matching live replay lazily inserts and commits its durable binding.
- Abort and normal deletion insert a binding if needed, then null its reference
  and commit it atomically with upload removal. Replay need not happen first.
- Once bound, identity lookup and deletion do not depend on the JSON field
  remaining present.

Older rows with missing uploader/key/fingerprint or malformed reserved metadata
cannot be reconstructed reliably. Deletion does not invent an identity for
them. Non-mapping legacy metadata also remains deletable without inventing a
binding; six deletion scenarios reproduced a pre-integration exception and now
pass. Uploads already deleted before deployment have no recoverable request
identity and are not retroactively protected. Direct/out-of-band deletion of an
older **unbound** keyed row likewise cannot preserve its JSON identity; use the
application deletion paths. External writers must preserve the same contract.

Keyed creation and both deletion routes first take the existing database write
lock using `UPDATE team SET name=team.name`. Deletion then refreshes and locks the
team-scoped upload row, establishing **team before upload** ordering. This
serializes lookup, legacy binding, provider work, and commit with keyed creators
for that team, including distinct keys. It is a database lock, not an in-process
mutex. Holding it across provider work may increase contention. Completion only
locks its upload and does not acquire the team lock. Membership checks still
precede route execution; cross-team deletion never touches another team's upload
or binding. The database primary key independently forbids duplicate scope/key
records, and the unique upload FK forbids multiple live bindings to one upload.

Creation stores upload and binding in one transaction. Deletion commits upload
removal and null binding together. Rollback leaves the prior live row/binding
intact, or removes a newly inserted legacy binding. Lazy-binding failure leaves
the old upload available for a later retry. Abort retains its existing 503 on
database save failure; normal deletion retains its existing database-error
behavior. Direct handler callers must roll back/close failed transactions;
request dependency sessions close and roll back uncommitted changes.

This is **not distributed exactly-once execution**. Storage success followed by
database rollback/crash may leave provider state different from database state.
In particular, creation can orphan a multipart upload before its database
commit, and cancellation/deletion may affect storage even when its database
transaction fails. Tombstones do not guarantee storage cleanup, eliminate
orphans, reconcile failed transactions, or provide automatic database retries.
Lock timeouts, old read snapshots, and database-specific isolation failures may
fail rather than transparently replay. Only a committed tombstone establishes
durable rejection. No live PostgreSQL concurrency guarantee is claimed.

## Focused offline verification

Before implementation, both concrete tests (same request UUID after abort and
after ready-film deletion) returned HTTP 201 and created another mocked multipart
upload instead of the required 409. They now pass with the exact detail above.

`backend/tests/test_film_upload_tombstones.py` covers both deletion paths, older
keyed rows, lazy live binding, original-uploader scoping, independent new keys,
fingerprint conflicts, keyless and malformed historical metadata, permission
boundaries, lost JSON metadata, creation/deletion/lazy-binding rollback, provider
failure, database FK deletion and ID reuse. File-backed SQLite tests overlap
deletion and replay in both lock-acquisition orders on separate sessions for
both new and older rows, with storage/dispatch forbidden on replay. These tests
establish only the local SQLite scenarios exercised.

Migration tests run revision 0017 upgrade/downgrade against minimal parent tables
in an in-memory SQLite database with FK enforcement, verify no historical
backfill, primary/unique constraints, null-reference retention and principal
restrictions, and inspect the local Alembic head. PostgreSQL DDL is generated
offline without a PostgreSQL connection. These are not live migration tests or
a full historical-schema upgrade qualification.

The 22 new tombstone tests and 141 existing focused tests passed together (163
tests total) under the process-wide socket guard below. `git diff --check` also
passed. No live database, network operation, dependency install, deployment,
inference, or commit was performed.

From `backend/`, run the focused tests with storage mocked and a process-wide
network guard:

```sh
DATABASE_URL=sqlite:// SENTRY_DSN= AWS_EC2_METADATA_DISABLED=true .venv/bin/python - <<'PY'
import unittest
from unittest.mock import patch

names = [
    "tests.test_film_upload_tombstones",
    "tests.test_film_upload_creation",
    "tests.test_film_abort",
    "tests.test_film_delete",
    "tests.test_film_upload",
    "tests.test_film_parts_recovery",
    "tests.test_shot_events",
    "tests.test_worker_event_results",
]
with patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden")):
    result = unittest.TextTestRunner(verbosity=1).run(
        unittest.defaultTestLoader.loadTestsFromNames(names)
    )
raise SystemExit(not result.wasSuccessful())
PY
```

Full-suite verification and integration/release readiness remain parent tasks.
