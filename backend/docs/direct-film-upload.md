# Recoverable direct film upload

Device uploads use fixed-size 64-MiB parts, except the last part, and a maximum
5-GiB source. The server signs allowed part numbers, reads the actual R2 part
record and completes the object; it never accepts browser-supplied ETags.

`POST /teams/{team_id}/film/{upload_id}/upload/complete` is retryable after a lost
HTTP response. Already-completed uploads return their current processing, ready
or error state without completing storage or starting another processing job.
The response does not claim processing succeeded when the state is `error`.

Completion serializes on the upload row with a PostgreSQL row lock and refreshes
previously loaded ORM state. Parts must have exactly the expected consecutive
numbers and individual byte sizes, not just the expected combined length.
SQLite unit tests exercise the sequential contract, not PostgreSQL concurrency.

If R2 reports `NoSuchUpload`, the server checks the unique destination object.
Only an object whose byte length exactly matches this upload can recover the
transition to processing. This handles completion succeeding in R2 before a
database commit or response was lost. Missing, inaccessible or size-mismatched
objects never count as success, and unrelated provider failures are not treated
as completed uploads. Byte-length verification is recovery evidence, not a
content hash, container check or film-quality guarantee.

The background task starts processing after the database commit. If the API
restarts before that task runs, the regular server-side poller picks up sources
in `processing` with no job ID or dispatch timestamp. Dispatch uses an atomic
database claim and refreshes ORM state, so the background task and poller cannot
both launch the same pending row under normal transaction semantics. A local
fallback already in progress is not treated as an undispatched source. Existing
bounded retries clear the timestamp when explicitly cancelling an old job.

This does not guarantee exactly-once worker execution if the worker accepts a
spawn but the API crashes before persisting its job ID. A hard crash during a
committed local fallback also needs operational recovery; the poller does not
blindly relaunch that state. Incomplete multipart lifecycle cleanup is required.

Offline regressions:

```sh
cd backend
.venv/bin/python -m unittest tests.test_film_upload -v
```

## Browser upload recovery

### Stored-film resume recovery

Resume lists existing multipart parts before attempting completion. If storage
has already completed the multipart session but the database still says
`uploading`, the parts endpoint checks the final object size. An exact-size
object produces a specific recovery conflict rather than fabricated part
records. The browser refreshes the upload state, then calls the existing
completion endpoint only for that explicit recovery signal. Completion checks
the object again before committing processing. No film parts are resent.

A completion that wins between the initial status lookup and the parts request
is also reconciled by refreshing status after the conflict. `processing`,
`ready`, and `error` are returned as received states, not as a reason to start
another upload. Unknown conflicts, wrong sizes, failed status checks and
storage errors retain the original session. Pausing prevents a new completion
request; existing in-flight metadata calls still cannot be interrupted.

The focused transpiled-client harness reproduces five failures before the
client change and passes all thirteen cases afterward. Together with prior
upload/cancellation harnesses, 84 checks pass. These remain ephemeral mocked
API/XHR checks, not live R2 or browser validation:

```sh
node --test /tmp/aim-upload-parts-recovery.test.cjs \
  /tmp/aim-upload-cancellation.test.cjs \
  /tmp/aim-film-upload-idle.test.cjs \
  /tmp/aim-film-upload.hWTcdQ/reliability.test.cjs \
  /tmp/aim-film-upload.hWTcdQ/completion-contract.test.cjs
```

Deploy the recovery-aware backend before the client to enable this path.
Older backends continue returning a storage error for the missing multipart
session; the client preserves the session rather than inferring success.
Exact byte length is recovery evidence, not film-content identity or validation.

### Cancellation state reconciliation

Cancelling a paused upload now waits for server confirmation before removing
its file/session, progress, or library row. Cancel and Resume share the upload
write lock, and both buttons are disabled while cancellation is pending.
Network, permission, conflict and provider failures preserve the paused upload
and show recovery guidance instead of silently claiming success.

If the cancellation succeeded but its response was lost, retrying may return
the resource-specific `404 Upload not found`; the client treats that as already
cancelled. Generic endpoint 404s and other errors remain failures. A conflict
after completion does not delete the completed film: Resume uses the existing
status lookup to reconcile it without sending the video again.

This keeps recovery in the current mounted page only. It does not persist a
File object or resume session across reloads, guarantee network cancellation,
or verify R2 cleanup. The existing browser unload warning still protects active
uploads; keeping this page open remains necessary during transfer.

## Browser part inactivity recovery

Each direct-to-R2 PUT now has a two-minute inactivity watchdog. Increasing
uploaded-byte progress restarts it; repeated progress notifications with the
same byte count do not. This is not an absolute upload-duration cap: a slow
transfer that continues making progress can take longer than two minutes.
Waiting indefinitely for the final HTTP response is also treated as inactivity.

A stalled request is aborted and uses the existing fresh-signing retry path:
four maximum attempts per part, with unchanged one/three/nine-second backoff and
four-worker concurrency. Persistent failure keeps the existing resumable session
for Resume instead of creating another film. Pause remains immediate; settled
requests remove their timer/listener, and late progress cannot update a retry's
progress record. Synchronous send failures follow the same cleanup path.

Offline fake-clock/XHR validation runs the actual transpiled TypeScript. The
first twelve focused cases produce five failures before this fix; thirteen now
pass. Two additional full-upload cases verify automatic stall recovery and
bounded exhaustion followed by Resume without a second upload session. Together
with existing reliability/completion checks, 47 test cases pass:

```sh
node --test /tmp/aim-film-upload-idle.test.cjs \
  /tmp/aim-film-upload.hWTcdQ/reliability.test.cjs \
  /tmp/aim-film-upload.hWTcdQ/completion-contract.test.cjs
```

These harnesses are ephemeral local verification artifacts, not a new frontend
test framework. They do not establish real-browser/R2 behavior or justify this
timeout for every connection. Browser suspension/background timer throttling
can delay it. Metadata API requests do not gain deadlines or transport
cancellation here, and sessions still do not survive reloads. No file-content
fingerprint or general same-sized-file identity guarantee is introduced.

## Lost upload-creation responses

The dashboard generates a secure UUID once per new file job and sends it as
`client_request_id` when starting multipart upload. Resume retains that identity
even if the first creation response never arrived and no upload session ID was
received. With the replay-aware backend deployed, repeating the same validated
payload returns the existing upload instead of creating another film. Changing
the payload for that identity is rejected rather than silently creating a new one.

The client reconciles creation responses just like resumed status reads: it
validates file size and part geometry, skips part operations when the upload is
already processing, ready or errored, and rejects unsupported states. A processing
error does not ask the coach to upload the same bytes again. UUID generation must
be available in the browser's secure context; otherwise intake shows an error
before starting a transfer.

All 53 local upload/API/dashboard harness checks pass, including a failed creation
followed by Resume that generates only one identity. TypeScript, targeted ESLint
and a production build are also checked. This remains offline verification, not
a live browser/R2 concurrency claim. The backend contract and transactional limits
are documented in `upload-creation-replay.md`.

Deploy the replay-aware backend before relying on this behavior: older backends
may ignore the optional key. No automatic creation-request retry or timeout was
added. A deliberate new upload uses a new key; identities still do not survive
page reloads. Revision `0017` now retains server-side deletion tombstones; see
`upload-replay-tombstones.md` for required migration and writer coordination.

## Cancellation after an interrupted request

If creation succeeded but its response was lost, Cancel now replays the same
creation payload and original `client_request_id` to recover that session before
aborting it. No video parts, signing requests, or completion requests are sent
during cancellation. If creation never committed, this reconciliation can create
an empty multipart session and immediately abort it; it does not resend the film.
Unknown sessions without a stable request ID are not created just to cancel.

Known sessions are read before cancellation. Already-processing, ready or errored
films are kept in the library rather than deleted as unfinished uploads. A lost
abort response is reconciled against the current row: only the specific
`Upload not found` response confirms absence; generic 404s and permission/network
errors do not. Ambiguous outcomes retain the recovered session and request ID for
Retry Cancel or Resume. Paused in-memory uploads now also register the browser's
leave-page warning, subject to browser support and interaction requirements.

Two dashboard regressions demonstrated false cancellation success without any
server call and loss of an unknown session when cancellation could not be
confirmed. The expanded local harness has 18 cancellation/UI checks and all 71
combined upload checks pass:

```sh
node --test /tmp/aim-upload-cancellation.test.cjs \
  /tmp/aim-film-upload-idle.test.cjs \
  /tmp/aim-film-upload.hWTcdQ/reliability.test.cjs \
  /tmp/aim-film-upload.hWTcdQ/completion-contract.test.cjs
```

These are ephemeral offline harnesses, not browser/R2 verification. Cancellation
is serialized against completion on the backend; see `upload-abort-contract.md`
for storage/transaction failure handling and exact responses. Deploy the
replay-aware backend before the new cancellation workflow. Durable deleted-key
tombstones require revision `0017`; no cross-reload session persistence,
transport deadline, or exactly-once storage guarantee is added. If storage
already contains the film but the row is
still uploading, cancellation retains it for completion reconciliation rather
than claiming it was cancelled.

The browser recognizes only the exact matching-key tombstone 409 as confirmed
cancellation. It does not invent an upload ID when the original creation response
was lost. Resume receiving that terminal response releases its pending job and
shows new-upload guidance rather than trapping the coach in a Resume loop.
Other conflicts and permission failures remain recoverable/uncertain errors.
Three new client/UI regressions failed before this integration; all six new
cases and the existing harnesses pass (90 checks total). TypeScript/lint and
local tests do not establish real-browser/provider behavior.
