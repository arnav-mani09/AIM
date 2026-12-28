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

Failed or ambiguous control POSTs are not automatically replayed. Part PUT
retries remain bounded to four attempts with the existing delays. A storage 403
now obtains a fresh URL for that same part before the next permitted retry;
other PUT failures keep the original URL. The signing route only validates the
active upload and generates URLs; it does not create or complete storage.
Renewal occurs after backoff and is skipped on cancellation or after the final
allowed attempt. A failed renewal is not automatically replayed and preserves
the session for explicit Resume. Creation, completion and cancellation are not
automatically retried by this change. An uncertain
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

## December 28 rejected-URL recovery

Previously every PUT retry reused the same rejected URL. A synthetic storage
403 followed by an available fresh URL therefore exhausted all retries instead
of recovering. Five added cases cover successful renewal of only the rejected
part, the four-attempt limit, renewal failure without POST replay, cancellation
before renewal and cancellation during renewal. Against the parent source,
four new cases fail and the pre-renewal cancellation control passes. Existing
503 retry controls still verify no extra signing request for those failures.

The storage error class carries only HTTP status, not URLs or credentials.
No live signed URL, R2 operation, browser or large-file transfer was used to
establish the synthetic behavior. A 403 is not proof that a URL expired; a fresh
signature may still be refused, in which case bounded failure/resume applies.

All 32 upload tests pass, followed by the complete frontend reliability scripts
and TypeScript via `python3 tools/check_coach_demo.py --suite frontend` under OS
network denial. Targeted ESLint and JavaScript syntax checks also pass. The first
post-fix test run exposed a VM-array prototype mismatch in a new assertion;
converting that array to the host realm fixes the harness, not production code.
