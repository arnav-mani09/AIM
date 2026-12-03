# Film upload cancellation contract

## Endpoint and exact responses

`DELETE /api/v1/teams/{team_id}/film/{upload_id}/upload` requires the existing
team membership/authentication dependencies. Error bodies below are JSON
`{"detail": "<exact message>"}`. Authentication/authorization errors retain the
existing dependency behavior and are not evidence of successful cancellation.

| Status | Exact detail / body | Client interpretation |
| --- | --- | --- |
| 204 | Empty body | Multipart abort (or verified missing session/object) and row deletion committed. Cancellation confirmed. |
| 404 | `Upload not found` | No upload visible for this team/id. A retry after a lost successful abort response returns this; treat this specific response as already absent. A generic endpoint 404 is not confirmation. |
| 409 | `Upload is not in progress` | Current row is not `uploading`, lacks a multipart id, or lacks a storage key. Row preserved; reconcile current status rather than deleting completed film. |
| 409 | `Film object already exists; complete the upload to reconcile its state.` | Multipart session is missing but destination object exists. Row preserved in `uploading`; completion may have succeeded in storage before its DB commit. |
| 502 | `Film storage is unavailable, try again` | Abort failed or object absence could not be established. Row preserved; retain the session and retry cancellation/reconcile. Includes missing storage configuration. |
| 503 | `Film upload cancellation could not be saved, try again` | Row deletion/commit failed and the transaction was rolled back. Storage abort may already have succeeded. Retain session and retry the same DELETE. |

Transport failures, unexpected 5xx responses, or ambiguous database commit
outcomes are not cancellation confirmation. Retain the recovered session and
retry/reconcile. The controlled 503 applies to SQLAlchemy deletion/commit
exceptions; this is not a guarantee that all database failures return 503.

## Serialization and storage reconciliation

Abort uses the same `_get_upload(..., for_update=True)` lookup as completion:
team-scoped `populate_existing()` plus `SELECT ... FOR UPDATE`. It reloads even
an identity-mapped ORM instance before checking status, key and multipart id.
The row lock is held through storage operations and deletion commit, or until
transaction cleanup on errors. With normal PostgreSQL transaction semantics,
this serializes abort against completion on the same row. A completed
`processing`, `ready`, or `error` row is never eligible for abort, even if a
stale instance previously said `uploading` or retained a multipart id.

Only `NoSuchUpload` from multipart abort triggers a read-only
`storage.object_size(key)` (`HeadObject`) probe. A missing multipart session
alone does **not** mean cancellation succeeded:

- Any returned object size, including zero or a size different from the expected
  film size, means the object exists: return the object-exists 409 and preserve
  the row. Abort does not decide whether that object is a valid completion.
- `HeadObject` error codes `404`, `NoSuchKey`, or `NotFound` establish absence
  for cleanup: delete the still-uploading row and commit, returning 204.
- Other storage errors, including access denial, missing bucket, transport
  failure and missing configuration, are ambiguous: return 502 and retain the
  row. Unrelated abort errors do not trigger a probe.

If storage abort succeeds but row deletion rolls back, retry sees
`NoSuchUpload`. The object probe then permits cleanup only when the object is
absent; an existing object still forces 409. Retrying after committed row
deletion returns the resource-specific 404. Abort never calls `delete_object`,
transitions the row to processing, or dispatches a worker. Revision `0017` now
retains keyed identities atomically with deletion; see
`upload-replay-tombstones.md` for its schema and release prerequisites.

## Frontend recovery integration

For a lost start response, replay the **same** `client_request_id` with the same
start payload, team and user against `POST .../film/uploads`. Existing start
behavior returns 201 with `{upload, part_size, part_count}`, including the
current `upload.status`; it does not require transferring any part bytes.
Reusing the id with different metadata returns 409 with
`client_request_id was already used for a different film upload`.

While cancelling, do not sign/resume/send video part bytes. Retain the recovered
session on ambiguous replay or abort failures. If replay returns `uploading`,
abort that recovered id. If it returns `processing`, `ready`, or `error`, do
not abort or re-upload: preserve/reconcile that existing film (`error` is not
successful processing). Other non-uploading states are not cancellable through
this endpoint. Once an id is recovered, retry DELETE on that id. A matching
creation replay after committed deletion now returns the exact tombstone 409
documented in `upload-replay-tombstones.md`, without creating storage. The client
treats that explicit response as confirmed cancellation, not an ambiguous conflict.

For object-exists 409, the existing `POST .../film/{id}/upload/complete` can
reconcile storage completion without sending part bytes. Its existing recovery
requires the object size to equal the expected upload size. It returns 200 with
the current upload, or 409 for a size mismatch, or 502 when storage cannot be
verified. Existing `processing`/`ready`/`error` rows without a multipart id are
returned unchanged. A genuine recovered transition to `processing` schedules
the existing completion background task; abort itself never does so. Do not
discard a recovered session merely because reconciliation failed.

## Offline validation and limits

```sh
cd backend
.venv/bin/python -m unittest tests.test_film_abort tests.test_film_upload -v
```

The new abort regressions were run against the original handler before fixing
it: they demonstrated stale completed-row deletion, missing-session retry
failure, and uncontrolled configuration/database error responses. Tests use
in-memory SQLite, mocked storage, and a socket-connect guard. They cover stale
ORM status/key/id reload, PostgreSQL SQL compilation with row-lock intent,
missing/existing objects, storage failures, deletion rollback after a flushed
delete, retries, and completion reconciliation. SQLite tests and SQL
compilation are **not live PostgreSQL concurrency proof**. No live database,
storage calls, migrations, installs or worker dispatch are needed.
