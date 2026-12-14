# Link-import retry reliability

The dashboard now supplies the optional `client_request_id` supported by the
backend link-import endpoint. The same unchanged submission reuses its UUID
after an ambiguous response loss or service failure. A changed payload or an
acknowledged response starts a new explicit intent; this is not content deduplication.
Confirmed HTTP 409 conflicts clear the rejected intent for the next explicit submit.

Pending intents are isolated by authentication token and team in component memory.
Neither private source URLs nor tokens are written to browser storage or logs.
Returning to a previous team retains its last ambiguous intent while mounted.
Reloading/unmounting loses that intent: refresh the library before resubmitting
after a reload. Multiple tabs do not share intent state. A compatible backend is
required; an older backend that ignores the UUID cannot provide replay protection.

Late success/error responses cannot replace a different team's library, feedback,
or form draft. Accepted imports invalidate earlier library reads. Returned ready,
processing, importing, and error states receive appropriate feedback. Terminal
errors retain the form rather than reporting success or clearing the coach's input.

## Offline reproduction

From the repository root:

```sh
node aim-app/scripts/check-link-import-retries.cjs
before=$(mktemp)
git show 098c484:aim-app/app/dashboard/page.tsx > "$before"
node aim-app/scripts/check-link-import-retries.cjs "$before"
rm "$before"
```

The original 12-case harness passed 1 case and failed 11 before the fix. The
expanded harness passes all 15 cases, including ambiguous HTTP 503 responses,
returning to a prior team, and unavailable UUID support. Unsupported browsers
receive a secure-connection message before the submit lock is acquired. The
harness extracts and executes the actual TypeScript handler
with deterministic UUIDs, deferred API responses, and in-memory form/state refs.
It does not mount React or certify browser, deployment, or live storage behavior.

Related validations: clip playback (13 checks), unknown points (30 checks), legacy
possession values (64 checks), application TypeScript, and targeted ESLint pass.
Direct multipart upload and resume behavior are outside this change.

The backend's durable replay contract, deletion tombstones, migration requirements,
and remote-dispatch limitations are in `backend/docs/link-import-replay.md`.
In particular, this does not guarantee exactly-once Modal execution after a
spawn-before-commit crash, nor that an expired private link can be recovered.
