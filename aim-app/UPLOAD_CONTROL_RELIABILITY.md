# Upload control reliability

Upload creation, session lookup, part listing, signing, completion, and cancellation
have a 30-second deadline covering response headers and JSON body consumption.
Pause signals reach these requests; sibling worker failure cancels pending signing.
The deadline races the operation so even a transport that ignores abort cannot
hold Pause or Resume indefinitely. Cancellation's DELETE accepts an empty success
body and retains its confirmed-missing behavior.

The upload-only wrapper preserves `TeamApiError` status/detail contracts used for
404, 409, tombstones, and completion reconciliation. Existing `coachRequest` is
not used because it discards HTTP status and requires JSON on successful DELETE.
Unrelated team API functions and the XHR part implementation are unchanged.

Control POSTs are not automatically replayed. Part PUT retries remain bounded,
using the signed URL obtained once for that part. A signing failure or expired URL
can be recovered with explicit Resume, which obtains a new URL. An uncertain
completion retains the upload session; Resume first fetches its current state.
An uncertain creation leaves the caller's original `clientRequestId` intact;
explicit Resume must reuse it to reconcile server-side rather than create a new
logical upload. Do not discard this identity or a known session on timeout/pause.

Run `node --test scripts/check-film-upload.cjs` from `aim-app`. Tests transpile
actual upload and team API source into a VM with synthetic fetch/XHR and manually
expired control timers. Coverage includes stalled headers, successful/error JSON
bodies, pre-abort, pause in each control phase, no automatic POST replay, uncertain
creation/completion recovery, tombstones, empty DELETE responses, and typed HTTP
errors for null/primitive/malformed validation bodies. These are
offline regressions, not browser, live backend, or R2 interoperability tests.
