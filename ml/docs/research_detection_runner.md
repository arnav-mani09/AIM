# Research detection runner reliability

## Reproduced failures

`worker/run_detection.py` is the manual research launcher, not the website's
processing dispatcher. Its old dictionary comprehension spawned duplicate keys
before overwriting their handles: requesting first/second/first started three
GPU jobs but waited for only two. If a later spawn failed, already-started call
IDs had not yet been printed. Its broad polling handler also retried ordinary
completed-job errors indefinitely, including malformed-detector and failed-decoder
exceptions. A remote built-in `TimeoutError` was indistinguishable from its own
60-second polling timeout and silently polled again.

These are CPU-only mocked reproductions, not paid GPU experiments. Five initial
tests produced eight failed assertions against `93022dd`. A further partial-launch
regression reproduced the missing call-ID log before its separate fix. An initial
baseline timeout reproduction needed termination because it entered the very
unbounded polling path under test; the committed harness uses a finite synthetic
result sequence so running it against the old source terminates deterministically.

## Changes

- Deduplicate keys in argument order before launching, and do no Modal lookup for
  an empty input list.
- Print each acknowledged call ID immediately, before attempting the next spawn.
- Use the SDK's indefinite `get()` wait, eliminating local polling timeouts and
  their collision with a remote worker's built-in `TimeoutError`.
- Reconnect only for explicit Modal connection failures, terminated gRPC streams,
  or the retryable gRPC status family used by the installed SDK. Permission and
  invalid-request failures propagate immediately; ordinary job/runtime/decoding
  exceptions are no longer mistaken for connection loss.
- Retry the existing call handle, never spawn a replacement during reconnection.

The status family matches the installed Modal transport's `grpc_utils.py`:
deadline-exceeded, unavailable, cancelled, internal and unknown. Installed SDK
`_process_result` restores ordinary remote exceptions rather than always wrapping
them in `RemoteError`; the old class-name heuristic therefore did not identify
all completed failures. The new code uses public exception classes from the
already installed Modal/grpclib dependencies, not those private implementation
functions.

## Validation and limits

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest worker.test_detection_runner -v
```

All six tests pass. They AST-load the real runner function and simulate calls,
printing, delays and exception classes. A separate network-denied import/smoke
check under `backend/.venv/bin/python` verifies the installed public imports,
zero-argument behavior and propagation of synthetic terminal errors with Modal
lookup/spawn mocked. No actual functions are discovered, spawned, cancelled or
read from the service.

Repeated command invocations still launch new jobs. There is no durable resume,
checkpoint lookup, completed-artifact deduplication or exactly-once dispatch;
the inaccurate old module documentation claiming otherwise is corrected. A
failure can leave previously acknowledged jobs running; their IDs are now logged
as soon as available. A provider accepting a spawn but losing its response remains
ambiguous. Recognized transport failures can still retry indefinitely; other
errors fail visibly rather than being assumed transient. No production worker,
model threshold, inference behavior, cache, training or accuracy metric changes.

Full ML/worker discovery passes 852 tests with network access denied after these
changes. Whitespace checks pass. No GPU job was run to validate this launcher.
