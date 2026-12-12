# Committed link-import replay safety

`POST /api/v1/teams/{team_id}/film/import` now accepts an optional UUID
`client_request_id`. A client must reuse that key for retries of the same import
intent and use a new key for an intentionally different import. Legacy callers
without a key retain distinct-import behavior.

## Contract

- The key is scoped to the authenticated user and authorized team. A team lock
  serializes creation/binding, using the existing durable `film_upload_request`
  table from migration `0017`.
- A matching committed request returns the same upload ID and current status as
  HTTP 202. Already dispatched, processing, ready, or failed imports are not
  restarted. A terminal `error` response is not a newly queued transfer.
- A committed importing row without a worker ID can be recovered using a matching
  retry's authorized source. Dispatch still reloads/locks the row, skips jobs
  already dispatched, and starts its deadline from the actual dispatch attempt.
- Changed title, notes, jerseys, or normalized source under the same key returns
  HTTP 409 before another dispatch. A key used for multipart intake also conflicts
  with link intake, in either direction.
- Deleting the film leaves the existing durable tombstone. Matching-key retries
  cannot recreate it; a deliberate new request key is required.

The fingerprint covers an explicit link-import kind, normalized direct-download
URL, and intake fields. Thus a Hudl notification wrapper and its identical decoded
target can represent the same request. Only the UUID and SHA-256 digest are saved
in reserved intake metadata/the request table; no plaintext source URL, query
token, or private download link is added to database fields, function arguments,
responses, or diagnostics. The source-derived digest is private internal request
metadata, not proof of source provenance or a credential-storage substitute.

The existing enabled/provider/URL checks still run before replay, and source URLs
remain confined to the existing private Modal-secret dispatch path. Invalid UUID
bodies retain the import endpoint's sanitized HTTP 422 behavior.

## Verification

```sh
cd backend
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest \
  tests.test_film_import tests.test_film_upload_creation tests.test_film_upload_tombstones -v
```

Eleven new endpoint regressions cover duplicate committed requests, changed
payload conflicts, current-state replay, pre-dispatch interruption recovery,
deletion tombstones, independent explicit/legacy intents, user/team scope,
cross-method collisions, UUID redaction, and normalized Hudl targets. Initial
endpoint tests reproduced 16 failures and one error before implementation.
Full backend discovery passes 504 tests.
All execution uses temporary SQLite and mocked worker/storage operations with
network denied. No new migration or dependency is introduced.

## Boundaries and rollout

This protects committed application requests; it is not content deduplication or
exactly-once remote execution. A worker can still spawn before a failed/crashed
job-ID commit, leaving an ambiguous external side effect. Incomplete dispatches
cannot be recovered without the retry's source URL because it is not persisted.
No automatic retry of a terminal failed transfer is added. New/changed signed URLs
are different payloads; use a new explicit key rather than changing an old intent.

The frontend must retain a key across ambiguous errors to benefit. Browser reload
or lost local intent state cannot infer a previous key. Compatible backend code
and migration `0017` remain prerequisites; migration `0018` is still required for
the broader stat release. Live PostgreSQL concurrency, deployed workers, Modal
secret access, R2 resources, and provider rollout remain unverified. No deployment,
live database operation, real import, upload, or paid call was performed.
