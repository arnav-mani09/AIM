# Read-only multipart parts recovery

`GET /api/v1/teams/{team_id}/film/{upload_id}/upload/parts` previously
returned a generic storage `502` when ListParts returned `NoSuchUpload`, even
when storage had already completed the multipart upload and the database still
recorded an uploading session. Resume lists parts before completing, so that
failure blocked the existing completion endpoint's recovery path.

## Contract

Normal parts responses are unchanged: `200` with part numbers and sizes, without
provider ETags. Non-uploading rows, missing multipart IDs and unsupported storage
URLs retain `409` with `Upload is not in progress`. Authentication, team
membership and team-scoped upload lookup still run before storage access.

Only an explicit ListParts `NoSuchUpload` triggers one read-only
`storage.object_size(key)` call (HEAD) at the route level:

| HEAD result | HTTP status | Exact `detail` |
| --- | --- | --- |
| Nonnegative integer size equals the positive integer expected size | `409` | `Film bytes already received; complete the upload to reconcile its state.` |
| Valid integer size differs from the expected size | `409` | `The completed film size does not match this upload.` |
| Missing object, inaccessible object, provider/transport/configuration error, malformed or ambiguous size, or unknown expected size | `502` | `Film storage is unavailable, try again` |

Other ListParts storage failures use the existing sanitized `502`, without HEAD.
In particular, generic `404`, `NoSuchKey`, `NotFound` and `AccessDenied` are not
aliases for `NoSuchUpload`. Error details are sanitized in the HTTP response;
the existing storage-error helper still logs/captures exceptions internally.

The GET never synthesizes parts, writes or deletes a database row, completes or
aborts multipart storage, deletes an object, or dispatches processing. It adds
no route-level retry loop; storage SDK retries remain unchanged.

After the exact-size conflict, callers can deliberately invoke the existing
`POST /api/v1/teams/{team_id}/film/{upload_id}/upload/complete` endpoint. That
endpoint independently rechecks storage, clears the multipart ID, transitions
the row to processing and schedules processing. Repeating that POST after the
transition remains idempotent. The GET conflict itself is not completion.

## Offline regression and validation

Before changing the route, the new exact-size regression was run with:

```sh
cd backend
.venv/bin/python -m unittest tests.test_film_parts_recovery.FilmPartsRecoveryTest.test_exact_size_conflict_is_read_only -v
```

It ran one test and failed with `502 != 409`, reproducing the demonstrated gap.

After the fix, the focused command is:

```sh
cd backend
.venv/bin/python -m unittest tests.test_film_parts_recovery tests.test_film_upload tests.test_film_abort -v
```

Result: **37 tests passed**, including ten new test methods with parameterized
subtests. The new tests exercise the actual FastAPI routes with SQLite, real
JWT authentication and membership checks, and mocked storage boundaries. They
check exact response details, normal parts, terminal conflicts, provider codes,
transport/configuration failures, malformed HEAD results, cross-team/missing
rows, unchanged row snapshots, absence of database writes and destructive storage
calls, and GET conflict followed by existing POST completion and idempotent retry.
Socket connections are forbidden in the new suite; processing is mocked.

This is not live R2, browser, PostgreSQL concurrency or worker/inference
validation. No network, installation, deployment or migration is needed. Size
equality is not a content fingerprint or proof of file identity. A HEAD result
is a point-in-time observation, not an atomic guarantee against concurrent
storage changes; completion retains its own independent checks. Frontend
handling of the conflict is outside this backend change.
