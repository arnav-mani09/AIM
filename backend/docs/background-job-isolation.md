# Background film-job failure isolation

## Demonstrated gap

The unattended poller calls proxy dispatch/collection, import collection,
detection dispatch/collection, and event dispatch/collection in sequence. An
unexpected exception for one upload previously escaped the loop, so later uploads
and later stages were not visited during that sweep. Repeated failure of the same
early upload could repeatedly block unrelated films without a coach keeping a
page open. The outer poller catches errors but does not resume an aborted sweep.

Eight initial synthetic regressions reproduced this behavior: one for each of the
seven stages, plus an actual SQLite integrity failure leaving the shared session
in a failed transaction. All eight errored before the fix.

## Change

A shared batch runner isolates each upload callback. On an ordinary exception it
rolls back the current transaction, reports the operation, upload ID, and exception
type through the existing sanitized reporter, then continues. Import collection
uses the same runner. Expected per-job status handling remains in the existing
stage methods; the runner does not invent successful results, advance a failed
job, or discard saved outputs.

Uncommitted mutations from a failed job cannot leak into a later upload's commit.
Unrelated uploads in the same stage and eligible jobs in later stages can proceed
within the same sweep. Exceptions such as `KeyboardInterrupt` are not swallowed.
No worker arguments, retry counters, timeouts, schemas, endpoints, or frontend
contracts changed.

## Verification

```sh
cd backend
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest \
  tests.test_pending_job_isolation tests.test_film_import tests.test_film_processing -v
```

Ten new tests exercise all seven stages, transaction rollback after an actual
constraint violation, rollback of ordinary pending mutations, later-stage
progress, value-free failure reporting, and process-interrupt propagation.
Fixtures use temporary local SQLite databases and mocked worker callbacks. The
focused run passes 94 tests; full backend discovery passes 478 tests with network
denied. No live database, worker call, upload, inference,
network access, migration, installation, or deployment is required.

## Limits

The batch's initial selection query can still fail and abort the sweep. A failed
rollback also escapes: continuing on an unusable database session is not safe.
There is no new quarantine/backoff policy for permanently failing jobs; they
remain visible to the next poll and emit an error report when attempted again.
The runner cannot undo an earlier committed change or external worker/storage
side effect. It does not establish exactly-once dispatch, live PostgreSQL
concurrency, worker availability, or release readiness. Existing locks and
per-stage recovery contracts remain the authority for those behaviors.
