# Fail-closed worker film metadata

## Demonstrated problem

The worker's shared `_probe` accepted nonfinite/nonpositive container durations,
boolean durations, and missing/noninteger/nonpositive video dimensions. Direct
file uploads do not pass through the link downloader's separate metadata checks.
Using synthetic ffprobe responses, the actual `_make_proxy` published proxy and
thumbnail artifacts with a NaN duration or missing width. The actual detector
wrapper also passed malformed metadata into its detector and published the
synthetic result. Neither finding establishes a failure on a real uploaded game.

Unrestricted probing additionally supplied no subprocess timeout, unlike the
existing restricted-link path. A stalled direct-file probe could therefore use
the enclosing worker's remaining lifetime.

## Changes

`worker/film_worker.py` now rejects malformed root/container/stream metadata,
requires a finite positive duration and a video stream with positive integer
dimensions, and bounds both probe modes to the existing 120-second limit.
Duration strings remain supported; booleans are not numeric evidence. Errors
stop before proxy encoding, detector invocation, or artifact publication.

Valid fractional durations, source dimensions, audio detection, encoding flags,
thumbnail timing and restricted protocol/container flags remain unchanged.
The metadata-validation change does not choose different video streams, alter
detector thresholds, or estimate whether basketball is visible. A subsequent
orientation fix is documented in `film_orientation_integrity.md`.

## Verification

```sh
ml/.venv/bin/python -m unittest worker.test_film_probe -v
```

The 14 test methods execute AST-isolated actual worker functions with synthetic
ffprobe JSON, fake storage and a fake detector. Against `ce9cf95`'s worker source,
they produce 38 failing assertions and nine errors, including subtests. Against
the fix all 14 pass, including valid proxy/detector controls. No Modal import,
real film decoding, inference, storage calls, training or network is involved.

The combined ML/worker suite passes 671 tests with network access denied.
Backend import, preflight, processing and worker-result suites pass 166 tests.
`git diff --check` passes. These results are correctness/contract evidence, not
a model-accuracy gain or live deployment verification. The worker must still be
deployed through the authorized release process before this runs remotely.
