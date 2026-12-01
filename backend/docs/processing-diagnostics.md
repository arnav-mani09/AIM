# Safe processing failure diagnostics

Film-processing exception messages can contain temporary signed download URLs,
local paths, or full subprocess commands. The processing service no longer copies
those arbitrary messages into its persisted coach-facing errors, explicit stdout
diagnostics, or explicit Sentry exception reports.

Dispatch, collection, cancellation, gateway and duration-probe failures instead
report a fixed operation name and exception class, plus the upload ID where
available. Sentry receives a message rather than the original exception object.
Persisted failures explain the failed stage and suggest retrying. Proxy dispatch
still falls back to local duration probing; detection/event dispatch remains
retryable; failed collections retain their existing stage transitions. Finalization
records a safe error but still raises its original exception to preserve rollback
and caller behavior.

Six regression methods exercise ten failure paths with synthetic private URL,
signature and filesystem markers. They inspect stored errors, printed diagnostics,
and explicit Sentry calls, alongside existing recovery and retained-output tests.

```sh
cd backend
.venv/bin/python -m unittest tests.test_processing_diagnostics tests.test_film_processing tests.test_worker_event_results tests.test_worker_processing_results -q
```

This is a bounded change to this service's explicit exception handling, not a
repository-wide redaction guarantee. Existing database errors are not rewritten.
Caller tracebacks, decoder stderr, success metadata, other services, and Sentry
SDK request/context/breadcrumb configuration remain outside this verification.
No live worker, storage, gateway or telemetry calls are required by these tests.
