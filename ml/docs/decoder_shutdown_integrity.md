# Bounded detector decoder shutdown

## Reproductions and fix

The detector decoder previously used unbounded `proc.wait()` during normal EOF,
early consumer closure, and read failures. Cleanup exceptions could replace
the read error, and a process-exit race during `terminate()` skipped reaping.
Seven new synthetic regressions produced three failures and four errors before
the fix, without starting ffmpeg or opening film.

`worker/vision.py` now closes the output stream, attempts termination when the
consumer stops early, and waits at most five seconds. A timeout triggers a kill
attempt followed by one further five-second wait. Process-exit races do not skip
the wait. A decoder that times out after EOF cannot be reported as successful,
even if the subsequent mocked kill/reap returns status zero.

Cleanup still runs if pipe closure fails. Existing read/incomplete-frame errors
remain the primary exception rather than being replaced by a secondary close,
signal, or wait failure. Normal successful decoding retains the same frames,
timestamps, and exit-status checks. No detector/tracker/stat rules changed.

## Validation

On December 10, 2026, the focused vision, timebase, and checkpoint suites passed
**44 tests** with network access denied:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest worker.test_vision worker.test_timebase \
  worker.test_checkpoint_contract -q
```

All decoder subprocesses, timeout responses, pipe failures, and exit races in
these tests are mocks. No real-film decoding, inference, training, installs,
live-state operations, or deployment ran. This is bounded shutdown logic, not a
source-read stall timeout or proof that an OS process can always be reaped.
Forced-shutdown failure during an existing exception preserves that original
exception. The worker execution timeout remains an independent boundary.

Combined ML/worker discovery with the coordinate-space follow-up also passes
**605 tests**; the previously documented import-isolated safety suite remains
separate.
