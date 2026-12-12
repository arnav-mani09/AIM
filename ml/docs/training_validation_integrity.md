# Training validation output integrity

## Reproduced failures

`train_modal.predict_val` previously exported the downloadable model before
validating a single image. Failure later in validation therefore left a new model
artifact without completed validation results. A decoded image with different
dimensions from its annotations silently changed box-coordinate interpretation.

The validation serializer also cast fractional class IDs to integers, selected the
first result from an oversized output batch, accepted invalid geometry/confidence,
and allowed nonfinite values into predictions. A missing checkpoint AP was
reported as zero; malformed or nonfinite AP values could reach the summary.

The initial seven synthetic tests produced 27 failing assertions and two errors
against the previous implementation. Valid prediction and empty-output controls
passed. These tests replace OpenCV reads, Torch operations, YOLOX transforms,
models, and postprocessing with in-memory stubs; they do not run inference.

## Bounded changes

- Require an existing finite numeric `best_ap` in `[0, 1]`; genuine zero remains
  valid. Missing values are failures, not invented zero measurements.
- Require each decoded image to have three channels and exactly the annotation's
  width and height before executing its model call.
- Require one postprocessed result per input image.
- Require prediction rows to contain seven finite numeric values, an integral
  class in range, ordered box corners, and confidence factors in `[0, 1]`.
- Reject nonfinite projected boxes before returning serializable predictions.
- Export model weights only after the complete validation loop succeeds.

Valid prediction coordinates, object/class confidence multiplication, class
meaning, cutoffs, NMS, preprocessing, and downloadable model format are unchanged.
The internal YOLOX training checkpoint still uses its existing full-state loader;
this change does not reinterpret it as a weights-only checkpoint. Production's
separate safe model-only loader is unchanged.

## Validation

Nine synthetic methods cover the initial repros plus a late failure after one
valid image and malformed nonsequence row payloads. The full training-contract
suite passes 55 tests under both existing Python environments:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools \
  ml/.venv/bin/python -m unittest test_training_contract -v
```

Use `python3` in place of `ml/.venv/bin/python` for the second environment. Full
combined ML/worker discovery passes 648 tests with network denied and no exclusions.
`git diff --check` passes. No real images, checkpoint loading, GPU operations,
training, inference, remote volumes, uploads, installs, or deployment are involved.

## Limits

This is structural correctness, not detector accuracy, source authenticity,
untouched-holdout status, class-order provenance, or GPU parity. The new checks run
in the training validation path; they do not add local launcher image decoding or
retroactively validate historical runs. Existing output files are not deleted on
failure, so an older artifact may remain in a manually reused output directory.
Weight-file writing and the later multi-file training summary publication are not
an atomic transaction. The checkpoint's AP is validated for shape/range, not
independently recomputed or cross-checked against these predictions.
