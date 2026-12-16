# Detector box serialization integrity

## Demonstrated failure

At `633cfbe`, valid detector boxes were rounded independently to one decimal
place when writing the tracks document. A positive extent smaller than the
rounding interval could therefore become zero. A synthetic raw YOLOX prediction
with center `(10.01, 10.01)`, extent `(0.02, 0.02)` and object/class probabilities
`0.9` passed actual CPU YOLOX postprocessing and actual CPU ByteTrack, but every
class published coordinates `[10.0, 10.0, 10.0, 10.0]`. This violates the positive
geometry contract enforced before serialization. Downstream consumers use box
extents for tracking context, shot zones and rim-relative geometry.

The expanded `worker/test_raw_detector_output.py` reproduces 13 failed assertions
before the fix: 12 class/extent subcases and an exact-coordinate preservation
control. Cases cover ball, player, referee and rim, with both dimensions narrow
and each dimension narrow separately. The synthetic model forward is mocked;
postprocessing and ByteTrack are the installed CPU implementations. No real
frames, checkpoint inference or source-film decoding are involved.

## Fix and compatibility

`worker/vision.py` now uses the same coordinate serialization for tracked players
and untracked classes. If one-decimal rounding retains positive width and height,
output stays unchanged. If rounding would collapse either dimension, the original
native-frame coordinates are retained for the entire box. The fix does not invent
a minimum size, inflate boxes, discard detections, clamp boxes to the frame, or
change class thresholds, NMS, tracker settings, confidence, timestamps or IDs.

The output already stores floating-point coordinates, so this requires no new
artifact or backend schema. Existing valid ordinary-sized box controls remain
exactly unchanged. Existing frozen tracks are not rewritten. This does not claim
that unusually small detections are true objects or that retaining precision
improves basketball accuracy on real footage.

## Reproduction

Run from the repository root with existing dependencies:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
  ml/.venv/bin/python -m unittest worker.test_raw_detector_output \
  worker.test_vision worker.test_timebase worker.test_detector_configuration
```

The two new methods also verify JSON round-trip geometry, confidence/identity
preservation and exact fallback coordinates. No inference, training, network,
installation, live operations or artifact refresh is needed for the tests.

Final focused validation passes 61 tests. Full ML/worker discovery passes 846
tests with network access denied, including unchanged ordinary-box controls.
`git diff --check` passes. GPU execution, real-film frequency of collapsed boxes,
historical artifact repairs and any accuracy improvement remain unverified.
