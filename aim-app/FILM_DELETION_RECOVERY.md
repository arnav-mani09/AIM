# Film deletion response-loss recovery

The dashboard preserves the existing confirmation before deleting a film. Each
upload has a scope-owned lock covering DELETE and reconciliation; duplicate clicks
in the same account/team scope do not prompt or send another request. Different
uploads remain independent. Old scope cleanup cannot unlock a newer operation.

After DELETE fails (including a timeout or DELETE 404), the handler makes exactly
one read-only `fetchGameUpload` request using the original token, team and upload.
Only that GET's typed `TeamApiError` with status 404 confirms absence. A successful
GET retains the film and original deletion error. Other GET errors retain the film
and explain that deletion is unconfirmed and refresh is needed before retrying.
Successful DELETE or confirmed absence removes only the selected local row,
invalidates outstanding library reads and refreshes the library. Scope changes or
unmount suppress stale updates and errors at every asynchronous boundary.

Both transport calls already have bounded waits in `teamApi`; this handler adds
no timers, polling or automatic DELETE replay. A deadline does not prove server
rollback. Confirmation is scoped absence, not a guarantee about storage cleanup.

Offline validation from `aim-app`:

```sh
node scripts/check-film-deletion-recovery.cjs
npx --no-install tsc --noEmit
```

The harness extracts and executes the actual dashboard handler with TypeScript
and deferred transport mocks. It checks confirmation, success, response loss,
presence, typed versus untyped 404, authorization/server/network/timeout read
failures, deliberate retries, per-upload locks, account/team changes and unmount
during DELETE and GET. It does not mount React, test live storage/authorization,
or prove browser transport deadlines; existing transport harnesses cover deadlines.

## Backend processing retry inspection (read-only)

`backend/app/api/v1/routes/film.py` locks the scoped upload for processing retry.
It commits `processing` before scheduling `_process_upload_async`; subsequent
requests seeing `processing` or `ready` return without scheduling another task.
`FilmProcessingService.start` conditionally claims only an unstarted processing
row before spawning, so the background poller and route task share that claim.
There is no definite double-launch from a lost HTTP retry response in this path.

There is a separate external-dispatch durability gap: `start` spawns the Modal
worker before committing its claim/job ID. Worker acceptance followed by process
death or failed commit can leave the database eligible for another dispatch.
This inspection cannot prove exactly-once external launch and is not a production
concurrency test. No backend changes are included.
