# Processing result consistency

Proxy, detection and event collectors reload the upload row while taking their
existing PostgreSQL row lock. A SQLAlchemy session may already hold an older
copy of that row; locking a query alone does not refresh that cached object.
Without refreshing it, a collector could use an old or missing job ID, use a
superseded start time to cancel a fresh job, or apply an event result using stale
team-orientation metadata.

The change uses `populate_existing()` on the three locked collection queries.
It preserves dispatch, retry, timeout and event-replacement policy. There is no
new review obligation for coaches.

## Offline verification

```sh
cd backend
.venv/bin/python -m unittest tests.test_film_processing -v
```

Nine regressions use separate SQLite sessions: six pending-job cases replace
cached old/missing job IDs and old timestamps; three successful-result cases
exercise proxy/detection handoff and current team orientation. The six initial
cases all fail on the original collectors. Tests mock Modal and storage and do
not claim to verify PostgreSQL concurrent locking or live job cancellation.

This does not provide exactly-once dispatch across spawn-before-commit crashes,
validate every worker result, or establish basketball-stat accuracy. Existing
release prerequisites and worker deployment requirements still apply.
