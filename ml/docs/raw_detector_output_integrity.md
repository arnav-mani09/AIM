# Validate raw model predictions before confidence filtering

## Demonstrated failure

The installed YOLOX postprocessor compares objectness times class confidence
against its cutoff before returning rows. A NaN score fails that comparison;
invalid geometry on a below-cutoff proposal is also discarded. Consequently,
the worker's existing finite-row checks run too late to distinguish invalid raw
model output from a genuinely empty observation.

Static CPU tensors reproduce this without loading weights or running inference:
all nine raw columns are independently assigned NaN, positive infinity and
negative infinity in an otherwise below-cutoff batch. Actual YOLOX postprocessing
returns `[None, None]`, and the previous worker publishes two empty frames.
This is a synthetic boundary failure, not evidence that deployed weights have
produced nonfinite predictions or a measured real-game accuracy problem.

## Fix

Before postprocessing, require a floating tensor shaped
`batch x proposals x (5 + classes)` with the expected frame batch count. Convert
to the existing float32 postprocessing representation and check finiteness
there, including overflow introduced by conversion. Reject invalid predictions
before they can be filtered into apparently successful empty frames.

The existing postprocessed row, class, box, confidence and batch checks remain.
No confidence cutoff, NMS threshold, sampling, tracker parameter, checkpoint or
valid-output rounding changes. Empty proposal axes and finite low-confidence
batches remain valid empty observations. A failed batch raises instead of
publishing a completed tracks document through the worker's existing boundary.

This does not validate every possible semantic error in raw proposals or prove
correct detections. It also does not alter the installed YOLOX implementation.

## Validation

```sh
ml/.venv/bin/python -m unittest worker.test_raw_detector_output \
  worker.test_vision worker.test_timebase worker.test_model_artifact_integrity -v
```

All 56 focused tests pass. The seven new methods use actual CPU postprocessing
and a static mocked model; no detector inference runs. Against `2f3b8fe`'s actual
`detect_and_track` function, they produce 34 assertion failures and five contract
errors across subtests. Errors arise from malformed raw return shapes/types,
not dependency failures. Valid finite controls still preserve boxes, scores,
empty observations, timestamps and partial final batches.

Existing row/timestamp test fixtures now provide shape-correct synthetic raw
tensors instead of opaque mock objects. Their postprocessed-output assertions
remain unchanged. At that checkpoint, the full ML/worker suite passed 715 tests
with network denied.

No game film, model loading, training, remote storage or paid calls are used.
CUDA behavior and synchronization overhead remain unmeasured; this is an input
integrity fix, not a latency or basketball-accuracy improvement claim.

## Probability-range follow-up

The installed YOLOX evaluation head applies sigmoid to objectness and each
class score. These fields are probabilities in `[0, 1]`, not raw logits and not
a distribution that must sum to one. Finite out-of-range values can also vanish
under confidence filtering or hide in a nonwinning class, so the worker now
validates every raw probability before postprocessing too.

Three additional methods demonstrate 13 failing assertions before this guard:
ten below-cutoff objectness/class range violations and three invalid nonwinning
classes behind valid maximum scores. Actual CPU postprocessing previously
discarded or accepted these without exposing the invalid fields. The endpoint
control verifies zero and one remain valid and that an accepted box still has
its unchanged score and coordinates. No confidence cutoff is raised or lowered.

All 59 focused detector/timebase/publication tests and the full 725-test ML/worker
suite pass after the follow-up, with network denied. CUDA cost and real-model
violation frequency remain unmeasured. No model weights, frozen data or basketball
rules changed, and no real inference ran.
