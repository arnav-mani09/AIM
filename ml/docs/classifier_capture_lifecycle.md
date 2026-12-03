# Point-classifier capture lifecycle

`three_point.classify` previously constructed an OpenCV capture without an
explicit release on success, failed opening, missing-frame returns, or raised
analysis errors. Native object destruction can eventually release a capture;
the audit does not establish a real process leak or failure incidence. The
demonstrated contract gap is that cleanup was left to object lifetime rather
than guaranteed before returning or propagating an error. Retained tracebacks
can extend the lifetime of function-local resources.

Five CPU-only regression methods in
`ml/tools/test_point_geometry_integrity.py::CaptureLifecycleTest` produced seven
failing checks before the fix: normal classification, no shots, an unreadable
frame, failed opening, read exceptions, fitted-arc exceptions, and worker
rollback after a fitted-arc exception. Captures and frames are synthetic; no
video or model is opened.

The public classifier now owns the capture with `try/finally`, while the
existing analysis body runs in `_classify` using that same capture. The public
arguments and return value are unchanged. Capture reopening in `read_at`
continues to use that same object. Existing classification mutations, per-shot
invalid-rim isolation, point thresholds, arc math, geometry clearing, and
worker atomic rollback are unchanged. Constructor failures create no capture
to release; cleanup failures are not suppressed or presented as success.

Focused verification:

```sh
ml/.venv/bin/python -m unittest ml.tools.test_point_geometry_integrity \
  worker.test_shot_events worker.test_jersey_mapping_isolation -q
```

All 63 tests pass, including valid synthetic 2/3 calls and unchanged rollback
outputs. Before-fix failures are preserved in
`/tmp/aim-classifier-capture-before.log`. This is a deterministic resource
lifecycle fix, not measured basketball accuracy, throughput, memory savings,
native decoder behavior, or deployment validation. No film decoding,
inference, training, network, installs, or cache refresh is involved.

The broad worker/ML suite passes 474 tests with socket connections forbidden.
The existing seven rescan-safety tests pass separately because their module
import-isolation assertion conflicts with combined discovery. Broad log:
`/tmp/aim-capture-lifecycle-final.log`.
