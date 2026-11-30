# Detector output integrity

## Scope and traced consumers

This is a synthetic, local software-integrity check, not a model-quality or
accuracy evaluation. Only `worker/vision.py`, `worker/test_vision.py`, and this
document are changed. No inference, checkpoint access, training, network,
installation, live-state operation, or threshold tuning was performed.

The producer/consumer path inspected before editing was:

1. `vision.detect_and_track`: batch postprocessing returns one YOLOX tensor
   (or `None`) per decoded frame; rows contain
   `[x0, y0, x1, y1, objectness, class_confidence, class_id]`. Coordinates are
   divided by the preprocessing ratio. Only player detections enter ByteTrack;
   other classes are serialized directly.
2. Installed `supervision==0.26.1`'s `ByteTrack.update_with_detections` associates
   tracks, then returns a subset of the current input detections with IDs, not
   arbitrary extrapolated boxes. Therefore validation belongs before tracking;
   no speculative tracker-output repair or association change is added.
3. Each emitted player box supplies the jersey crop and the track's
   `start`/`end`/`frames`. `color_groups` uses these measurements to group tracks.
4. `film_worker._detect_players` writes the returned document using ordinary
   `json.dump`, gzips it, and uploads it. Python's default JSON encoder accepts
   NaN/Infinity; it is not an integrity guard. A raised detection error prevents
   this successful-artifact path.
5. `worker/shot_events.py` and `worker/possession_events.py` feed the document
   into `ml/tools/game_window.py`, `shots.py`, `shot_split.py`, and
   `possession.py`. These consume box geometry, scores, IDs, groups, and times.
   In particular `shot_split.frame_at` and several possession lookups index
   `frames` by `round(time * fps)` or `int(time * fps)`: a silently dropped
   frame shifts later lookups even if their recorded timestamps remain correct.

## Reproduced failures before the production fix

The original eight decoder tests passed. With the new synthetic regressions
added and production still unchanged, the 19-test vision suite reported
**31 failures and 6 errors**, including parameterized subtests. Valid-output controls and the original
decoder tests passed. Concrete observations:

- Two pending frames plus one detector output returned only `[[0.0, []]]`.
  An empty output list returned `frames=[]` successfully. Extra outputs were
  ignored. The unchecked `zip(pending, outputs)` silently truncated either side.
- A ball row with NaN `x0` returned
  `[0.0, [[0, NaN, 2.0, 16.0, 16.0, 0.81, -1]]]`.
  `json.dumps(document, allow_nan=False)` rejected that otherwise-successful
  result. Other regression subtests cover NaN and both infinities in every
  detector field, inverted/empty boxes, and invalid confidence values.
- Class ID `0.5` silently became class `0` through `int(cls)`. Unknown classes
  and most malformed row shapes raised incidental errors; an empty `(0, 6)`
  tensor was silently accepted because no row was unpacked.
- A torso box `[-20, 0, 0, 20]` on a 40-by-20 image sampled unrelated pixels
  through NumPy's negative slice indexing rather than returning no crop.
  A partially visible white torso `[-10, 0, 10, 20]` returned no color instead
  of the visible white pixels. The tests also exercise negative vertical bounds.

## Bounded fix and retained behavior

- Require exactly one detector output per pending frame before processing the
  batch. A mismatch raises `RuntimeError`, including expected/actual counts.
- Require finite two-dimensional `Nx7` rows, known integral class IDs,
  positive-width/height boxes, and both confidence factors in `[0, 1]`.
  Invalid rows raise `RuntimeError` with the sampled frame time rather than
  silently dropping observations, relabeling classes, or poisoning the tracker
  and tracks artifact. `None` and `(0, 7)` remain legitimate empty detections.
- Clamp only integer torso crop bounds to the actual image dimensions before
  slicing. Fully invisible torso regions yield no measurement; partially
  visible regions use only their actual pixels.

Finite, positive-area boxes extending outside the image are deliberately not
clipped, dropped, or recast as an error. Detector padding/border proposals are
not proof of corruption. Changing these coordinates would change downstream
geometry and tracking semantics; only the demonstrated pixel-indexing bug is
fixed. The valid-output regression explicitly retains a negative rim coordinate.

Existing per-class cutoffs, objectness-times-class score calculation, NMS
threshold, ByteTrack activation/buffer settings, rounding, document schema,
model loading/preprocessing, color clustering, and stat rules are unchanged.
The regression uses the real installed CPU ByteTrack implementation and asserts
exact valid boxes/scores/IDs, scaling, timestamps, final partial-batch output,
track spans, strict JSON serialization, and weak-score continuation without
weak-score new-track creation. Detector/model/preprocessing calls are mocked;
no model forward pass occurs.

## Validation and limitations

Run from the repository root using the existing local environment:

```sh
ml/.venv/bin/python -m unittest worker.test_vision -v
ml/.venv/bin/python -m unittest worker.test_vision worker.test_shot_events worker.test_possession_events -v
git diff --check -- worker/vision.py worker/test_vision.py ml/docs/detector_output_integrity.md
```

Final results: **20/20 vision tests pass**, **44/44 combined worker tests pass**,
and the owned-file whitespace check is clean. The final vision total includes
one additional weak-score tracking preservation control beyond the 19-test
pre-fix run.

The local environment has supervision 0.26.1, torch 2.14.1, and NumPy 2.2.6;
the worker image pins torch 2.4.1 and NumPy below 2. Local synthetic success
does not establish GPU/model/runtime parity or correctness on real film.

Frame times remain the existing resampled `index / fps`, rounded to two decimal
places in the frames document; they are not original source packet PTS. The
tests establish ordered positional pairing, including empty detections and the
final partial batch, not original-source timestamp fidelity. A same-length
but reordered postprocess result has no independent provenance metadata to
detect. No source-PTS redesign, accuracy claim, or live artifact repair is made.
