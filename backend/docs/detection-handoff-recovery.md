# Detection dispatch and downstream handoff recovery

Detection launch now claims a ready, finished source with a conditional database
UPDATE before spawning the worker. A running or completed detection is not
replaced, a second launcher cannot overwrite the first launcher's job ID, and
attempt counts include failed spawn attempts. The claim is refreshed into the
current SQLAlchemy session before reading its source.

Only ready uploads with no unfinished multipart session, no detection job ID and
an unstarted, explicitly pending or failed detection can be claimed. The
`DETECTION_ENABLED` gate is unchanged. Invalid source references roll back the
claim without consuming an attempt. Explicit failed dispatches remain retryable;
the poller does not repeatedly retry them.

## Durable handoff intent

Two small gaps previously depended on the API process staying alive between a
database commit and the next worker launch:

- Proxy completion now records detection `pending` in the same transaction as
  ready playback when detection is enabled and has not started.
- Detection completion records event drafting `pending` alongside its tracks
  when there is no event job already running.
- A bounded stuck-detection retry also persists `pending` before relaunching.

The existing background poller recovers only those explicit pending intents.
It does not backfill every legacy ready film, automatically restart failed
jobs, enable detection or require a coach to keep a page open. Pending detection
respects the feature gate; pending event drafting requires ready playback,
completed detection and stored tracks. Existing timeout retry limits remain.
The existing string columns carry `pending`; no migration or API field is added.

## Offline verification

```sh
cd backend
.venv/bin/python -m unittest tests.test_film_processing -v
```

Fifteen additional regressions cover repeated/stale/concurrent launchers,
completed/running/ineligible uploads, unfinished multipart sources, disabled
detection, spawn failures, missing/invalid sources, both interrupted stage
handoffs, pending-event prerequisites and interrupted bounded timeout retries.
Eight of the first eleven cases fail on the original service. All 41 processing
tests pass after the fix, using temporary SQLite databases and mocked Modal.

These tests exercise local concurrency and committed recovery intent, not live
PostgreSQL row-lock behavior or Modal cancellation. A crash after a successful
spawn but before its job ID commits can still orphan that job and cause a later
retry to spawn again. No exactly-once billing, general crash recovery or model
accuracy guarantee is claimed. Worker deployment and release prerequisites are
unchanged; no paid jobs were started during verification.
