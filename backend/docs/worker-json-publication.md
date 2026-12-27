# Finite JSON at the worker publication boundary

## Demonstrated failure

The collector validated event calls but ignored auxiliary raw fields before
persisting them. A completed result with a valid event and
`window={"bad": {1, 2}}` passed schema validation. SQLAlchemy then raised
`StatementError` while serializing the Python set. After rollback, the old event
remained intact but the upload still had `events_status="running"` and the
completed job ID. Two consecutive synthetic polls reproduced the same failure.

Event `parts`, `rim` and additional `detail` fields could also bypass the
validated model and reach raw JSON columns. Python's default JSON encoder
additionally allows non-finite numbers, which are not standard JSON. SQLite
acceptance of those values is not evidence of PostgreSQL compatibility.

## Changed contract

`WorkerEventsPayload` now verifies that the complete raw dictionary can be
serialized to finite JSON before field validation or draft replacement. This
also applies to `WorkerEventsResult`, including auxiliary fields that Pydantic
otherwise ignores. Unsupported Python objects, circular containers and
NaN/infinite numbers are rejected with a validation error. Valid nested JSON and
unknown, JSON-compatible fields remain supported; no fields are normalized or
silently discarded by this check.

The collector uses its existing invalid-result path: a sanitized error, cleared
job ID and preserved prior rows, metadata and artifact reference. Later polling
does not recollect the rejected job. Direct event loads reject the same invalid
payload before deleting or adding rows. A coach can explicitly retry processing;
review remains optional. No migration, threshold or scoring change is required.

## Verification

Four regression methods in `backend/tests/test_worker_event_results.py` cover
malformed metadata, malformed event evidence, mutation-free direct rejection and
valid nested-JSON publication. The prior schema is loaded in memory from
`abe6540` for baseline checks; production files are not reverted to run them.
The fixtures use isolated SQLite and mocked workers with network access denied.
Against that prior schema, the new regressions produce six failing checks and
three serialization errors; the valid nested-JSON control passes. After the
fix, all 111 focused worker-result, shot-event, number-boundary, point-provenance
and processing-result tests pass.

```sh
python3 tools/check_coach_demo.py --suite backend
```

This verifies representability, not the basketball meaning of auxiliary fields,
all possible database failures, live PostgreSQL behavior, or model accuracy.
Historic stored rows and worker artifacts are not rewritten. Payload size and
resource exhaustion remain separate concerns; this is not a general-purpose
untrusted-deserialization sandbox.
