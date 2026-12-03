# Point geometry follow-up: offscreen shooter-mask bounds

## Demonstrated defect

This follow-up fixes one bounds bug in `three_point.blank_box`, not a threshold
or basketball decision rule. The helper clears the shooter's padded box from
the line-evidence image before `refine` searches for the shot's own painted arc.
It previously clamped slice starts but left negative slice stops unchanged.
NumPy interprets those stops relative to the opposite image edge, so a box
entirely outside the left or top edge could erase unrelated visible evidence.

The regression was written and run before the production fix:

- On a 60-by-96 all-one synthetic line map, box `[-40, 10, -10, 40]`
  incorrectly clears 2,944 of 5,760 pixels (51.1%). Its padded horizontal
  interval does not intersect the image. Box `[10, -40, 40, -10]` incorrectly
  clears 2,120 pixels (36.8%). Right/bottom offscreen controls already pass.
- On a 600-by-960 synthetic map with three line pixels at row 200,
  columns 449 through 451, the real `refine` helper with identity transform,
  angle 180 degrees and average radius 40 returns radius **50.0**. Applying
  the non-overlapping box `[-40, 140, -10, 210]` previously erased those pixels
  and changed that result to **None**. The fixed mask preserves **50.0**.

This is actual execution of the mask and refinement algorithms on synthetic
arrays, not a mocked refinement result or an inference run. It demonstrates
destruction of valid local line evidence and consequent loss of own-frame
refinement, not a measured wrong 2/3 call in a real game.

## Minimal fix and controls

Clamp each integer slice boundary to its corresponding image dimension before
clearing the copied image. This preserves existing padding, integer conversion,
inclusive box-end behavior and input non-mutation. A padded rectangle wholly
outside the image now has an empty intersection. Partially visible rectangles
still clear their visible padded portion.

Three new test methods cover all four offscreen directions, real downstream
refinement, and exact masks for an interior box and partially clipped boxes at
both image corners. Before the fix, those three methods produce three assertion
failures: two offscreen subcases and the refinement regression. The visible-mask
control passes unchanged. After the fix, all **31** methods in the focused
geometry suite pass, including the existing threshold, affine/ellipse,
rescaling, worker-publication, stale-geometry, no-takeoff, confidence and capture
lifecycle controls.

Validation command, using the existing ML environment with OS-level network
access denied and bytecode writes disabled:

```sh
PYTHONDONTWRITEBYTECODE=1 /usr/bin/sandbox-exec \
  -p '(version 1)(allow default)(deny network*)' \
  ml/.venv/bin/python -m unittest ml.tools.test_point_geometry_integrity -v
```

The pre-fix reproduction uses the same command with the test target replaced
by `ml.tools.test_point_geometry_integrity.ShooterMaskBoundsTest`.

## Scope and limits

Reviewed the existing geometry validation, prior-coordinate clearing,
unreadable-frame handling, degenerate transforms/arcs, no-takeoff behavior,
frame/ray sampling, bounds and confidence checks before selecting this defect.
The already-present strict transform validation, invalid-arc handling, empty
no-takeoff path, per-shot transform exception handling and capture `try/finally`
were not duplicated or changed. No new cutoff or confidence rule is introduced.

Only `ml/tools/three_point.py`, `ml/tools/test_point_geometry_integrity.py` and
this new document are changed. No worker/backend or other ML implementation is
modified. Classification tests mock capture construction and frame reads; no
real film is opened or decoded. No inference, network access, installs, cache
rewrites, commits, pushes, deployments or subdelegation are performed. No
cache-only parity experiment was needed; no cached prediction is changed.

The synthetic offscreen boxes exercise the helper's bounds contract; their
frequency in real tracker output is not established. There is no claim of
improved basketball accuracy, points totals, confidence calibration or holdout
performance, nor a measured rate of affected real shots. The fix prevents
unrelated pixels being erased; it does not validate offscreen shooter identity
or make an offscreen takeoff sufficient evidence for a point-value call.

## Parent verification, December 3, 2026

The same three failing assertions were independently reproduced by loading
only `blank_box` from the pre-fix git source into the current tests. No working
source was reverted. Output is retained at `/tmp/aim-mask-bounds-before.log`.
The current geometry suite passes 31 tests; the broad worker/ML suite passes
484 tests, plus seven import-isolated rescan-safety tests. Socket connections
were forbidden during those suites. The scoring-provenance foundations and
the exact jersey-color tie fixes are separate work; no measured basketball
accuracy change is attributed to this mask correction.
