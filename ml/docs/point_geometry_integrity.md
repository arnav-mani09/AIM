# Point geometry integrity

## Implemented fixes and current verification

The parent reproduced all ten baseline failures with expected-failure markers
disabled, then implemented bounded fixes in `three_point.py` and the worker's
shot-type confidence helper. The read-only audit below is historical evidence,
not the current implementation status.

- Rim normalization rejects nonfinite, reversed, zero-area, and nonrepresentable
  transforms before image warping. Each invalid rim is isolated to that shot;
  unrelated valid classifications remain publishable.
- Arc intersection returns unavailable for nonfinite/degenerate ellipses,
  nonpositive fitted contrast, invalid quadratic arithmetic, or a nonpositive
  ray distance. No minimum positive contrast cutoff was introduced.
- Unsupported arc geometry no longer becomes a `behind basket` two with a
  published court spot. It leaves points, margin, coordinates, zone, and line
  location unavailable. Classification clears stale geometry first.
- An empty observed ball path cannot establish a no-takeoff three. The existing
  heuristic is unchanged for nonempty paths.
- Nonfinite or nonnumeric margins cannot establish shot-type confidence.

The worker still represents an unclassified field goal as `fg2` using its
existing low-confidence fallback. These changes do **not** add unknown-valued
points to the API or solve uncertainty in team point totals. They prevent
unsupported geometry/confidence publication, not all unsupported statistics.

The initial strict baseline run produced ten assertion failures and five
passing controls (`/tmp/aim-point-geometry-before.log`). Those ten tests are now
ordinary passing regressions, with eight additional boundary/control methods:
23 geometry tests plus 28 existing worker shot tests pass, with no expected
failures. Valid affine mapping, rotated ellipse intersection, point thresholds,
nonempty-path heuristics, and successful worker publication remain covered.
Five later capture-lifecycle tests bring this module to 28 tests; see
`classifier_capture_lifecycle.md` for that independent reliability fix.

```sh
ml/.venv/bin/python -m unittest ml.tools.test_point_geometry_integrity worker.test_shot_events -q
ml/.venv/bin/python /tmp/aim-point-geometry-replay.py
```

The cached replay is a helper-only comparison of existing fitted ellipses and
track-derived no-takeoff candidates, with sockets and film capture forbidden.
It is not an end-to-end classifier rerun, fresh line fitting, or accuracy
evaluation. Its exact results and input hashes are saved in
`/tmp/aim-point-geometry-replay.json`. No film, inference, cache rewrite,
threshold tuning, training, or assist visibility change is involved.

Results: all 1,440 radius probes across the four cached positive-contrast arcs
are exactly unchanged. All ten track-derived no-takeoff candidates (six Mitty,
four Riordan) retain their previous helper calls. All six input file hashes are
preserved. This does not establish full-film output parity: line fitting was
not rerun. Broad worker/ML validation passes 443 tests with socket connections
forbidden; the existing seven-test rescan-safety suite runs separately because
its module-import isolation assertion conflicts with combined discovery.

Independent review identified that raising on a malformed rim initially caused
the worker's atomic batch rollback to discard unrelated valid calls. A mixed
valid/invalid worker regression reproduced six failures before the per-shot
catch (zero-height, reversed-width, and nonfinite rims, in both shot orders).
All six now retain the valid `fg3` at type confidence 0.85 while the rejected
shot has no geometry and uses the existing `fg2` fallback at 0.5. The catch is
limited to transform `ValueError`; unexpected classifier failures still use
the worker's existing batch rollback. Evidence:
`/tmp/aim-point-mixed-before.log`.

## Historical baseline: ownership and scope

`ml/tools/shot_value.py` does not exist in this checkout. The actual worker path is
`worker/shot_events.py::build_events` → `ml/tools/three_point.py::classify`.
Ownership was reported before editing: **only** this new document and
`ml/tools/test_point_geometry_integrity.py`. No existing file was edited, including
`three_point.py`, `worker/shot_events.py`, the already-modified `possession.py`
and `shot_split.py`, or other contributors' new files.

This was a baseline audit, **not an implemented production fix** at that stage.
The original suite recorded uncovered contracts as `unittest.expectedFailure`;
the parent has since removed those markers after implementing the fixes above.

## Historical baseline: existing coverage inspected first

- `worker/test_shot_events.py` already tests failure rollback, successful
  classification publication, shot-type confidence tiers, ordinary court spots,
  behind-rim coordinate clamping, and zone/value consistency.
- `ml/docs/inference_correctness_fixes.md` documents the existing copied-shot
  staging fix. A later classifier exception already prevents earlier partial
  writes and changed shooter identities from leaking into worker outputs or
  possession inputs. The classifier itself intentionally mutates dictionaries;
  that alone is not a new worker rollback defect.
- `ml/docs/stat_adapter_integrity.md` and worker tests cover rejection of
  nonfinite published court coordinates and invalid field-goal values. They do
  not make every internal calibration valid, or reject unsupported **finite**
  coordinates. No duplicate adapter or rollback fix was attempted.
- `ml/docs/points_accuracy.md`, `ml/tools/three_point_eval.py`, and the classifier
  module describe prior evaluation evidence. Those historical results were not
  rerun and are not measurements from this audit.

The runtime uses rim-normalized affine image coordinates and fitted ellipses,
not a calibrated physical-court homography. The tests do not introduce a new
court model or change basketball distances, line margins, or zone thresholds.

## Historical baseline: reproduced findings

### Invalid rim transforms: four baseline contract failures

Direct calls to the real `to_map` show:

- `[10, 20, NaN, 40]` returns a matrix containing NaNs without rejecting it.
- `[10, 20, Infinity, 40]` returns zero scale and a NaN translation: a singular,
  nonfinite transform rather than an explicit invalid-calibration result.
- `[30, 20, 10, 40]` returns negative scale on both axes, silently reversing both
  image directions. Positive determinant alone does not validate this transform.
- `[10, 20, 30, 20]` accepts a zero-height rim rectangle as a usable calibration.

These are malformed-input acceptance measurements, not evidence that a real
detector currently produces these boxes. The contracts ask the production owner
to reject invalid calibration, not repair rectangles or tune thresholds. A
zero-width rim already raises `ZeroDivisionError`; this audit does not present
that existing rejection as a newly discovered successful invalid transform.

### Invalid ellipse geometry: two baseline contract failures

For an ellipse centered at `(BX, BY)`, `arc_radius` returns NaN when its first
axis is zero, or when its rotation is NaN. Neither input is rejected or returned
as an unavailable radius. The tests allow `ValueError` or `None` as fail-closed
behavior. These are direct helper findings; no claim is made that these exact
malformed ellipses escape the worker's final event validator.

### Unsupported finite geometry can survive the worker: two failures

Both regressions run the **real classifier and real worker adapter**. Only shot
discovery/splitting, takeoff selection, capture/frame reading, image line maps,
fitted-arc results, and per-frame line refinement are synthetic dependencies.
Affine warping, ray intersection, point classification, court conversion,
confidence calculation, event validation, and scoring remain real.

1. A fitted ellipse centered 200 map pixels away from the floor origin, with
   axes `(40, 30)`, does not contain that origin. The real `arc_radius` returns
   `None`, explicitly documented in its code as an off fit. `classify` nevertheless
   treats this as `"behind basket"`: it publishes a two-point call, finite court
   coordinates and a zone. The worker accepts it and assigns shot-type confidence
   **0.60**. An invalid reference fit is not evidence that the shooter was behind
   the basket. This is a demonstrated reason/geometry integrity error, not proof
   that this synthetic shot's true basketball value was three.
2. A valid-shaped ellipse with **zero fitted contrast** is accepted as
   `"game average"` geometry without consulting that score. With synthetic feet
   60 map pixels from the origin and arc radius 40, the published call is `fg3`,
   margin **9.9 ft**, court spot **(0.0, 29.6)**, and shot-type confidence **0.85**.
   The fixture injects a zero-score return at the fitter boundary. It demonstrates
   absent downstream evidence validation, not that the real fitter emits this
   exact return on blank frames or on any particular real film. It does not
   propose a minimum positive contrast threshold.

The split input remains unchanged in the invalid-fit worker regression: existing
staging protects source dictionaries, but successful publication can still carry
unsupported geometry. This is distinct from the already-fixed exception rollback.

### Missing evidence and confidence: two failures

- With an actually empty synthetic ball path, the real `no_takeoff_points`
  returns **3**, not unknown. The absence of a close-ball observation is treated
  as positive long-shot evidence. This demonstrates no-evidence certainty, not
  a measured false-three rate or a new rule for observed long shots. The existing
  module already describes this no-takeoff heuristic; this audit adds a focused
  empty-observation regression rather than claiming the heuristic is new.
- The real worker helper `shot_type_confidence` returns **0.95** for
  `{points: 3, margin: NaN, arc_source: "own frame"}`. Nonfinite input must not
  establish high confidence. This is a helper-boundary reproduction, not a claim
  that NaN court geometry currently passes final worker validation. Confidence
  tiers are heuristic values, not calibrated probabilities.

## Historical baseline: correctness and validation

The new suite runs **15 test methods: 5 passing controls and 10 expected baseline
failures**. Controls verify affine center/width mapping and inverse round-trip,
image/rim rescaling invariance, analytic rotated-ellipse intersections, real
classifier inside/on/outside calls using the existing threshold, and successful
worker publication without mutating split input. Subcases are not counted as
independent test methods or as film accuracy samples.

```sh
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -m unittest \
  ml.tools.test_point_geometry_integrity -v
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -m unittest \
  worker.test_shot_events -q
```

The existing worker suite passes **28 tests**, including its already-present
rollback and hidden-category behavior. A strict replay with expected-failure
markers disabled in memory produces **10 assertion failures, zero errors, and
5 passing controls**. Thus expected failures were not import problems, missing
dependencies, decoder errors, or a substitute for claiming a fix. The original
strict command disabled the historical class's expected-failure markers. The
current equivalent needs no marker manipulation and passes:

```sh
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python - <<'PY'
import unittest
from ml.tools import test_point_geometry_integrity as audit
suite = unittest.defaultTestLoader.loadTestsFromModule(audit)
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
PY
```

All checks are CPU-only and synthetic. Capture construction and frame reads are
mocked before invoking classification; no footage is opened or decoded. No
inference, training, network requests, installs, live state, cache rewriting,
commits, pushes, or delegates were used. No identity attribution is added.
Assists remain hidden; no assist feature or visibility setting is changed.

## Unmeasured accuracy

No real-film frequency, 2/3 accuracy, shooter accuracy, points-total accuracy,
holdout performance, or confidence calibration was measured. No prediction cache
or historical accuracy result was refreshed. Synthetic acceptance/rejection and
finite-value correctness must not be reported as improved basketball accuracy.

The implemented fixes above retain existing thresholds and the worker's atomic
staging. Independent adjudicated evidence is still required to measure points,
player attribution, or generalization accuracy; synthetic regressions and cached
helper equivalence do not provide that evidence.
