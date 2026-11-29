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
