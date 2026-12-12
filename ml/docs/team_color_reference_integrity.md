# Team-color reference metadata integrity

## Reproduced failure

`worker.shot_events.group_names` previously passed tracker color centers directly
into NumPy distance comparisons. With centers `[[180, 128, 128], [180, NaN, 128]]`
and white/navy jersey names, the comparison selected the swapped team mapping and
returned `guessed=False`. NaN made both ordering and equality comparisons false,
so unusable evidence appeared to establish a named team assignment.

Malformed vector shapes could also fail with incidental indexing/type errors;
booleans and numeric strings could enter calculations without a clear contract.
Malformed references bypassed checks entirely when jersey names were absent,
despite the same metadata being consumed later by possession analysis.

The initial eight-method group-name suite produced 27 failed assertions and 15
errors against the previous implementation. Its existing valid/tied controls and
the new missing-evidence control remained valid.

## Change

Nonempty reference metadata must contain exactly two three-channel sequences of
finite numeric values, excluding booleans and strings. Invalid shapes or channels
raise `ValueError` before shot classification rather than inventing a mapping or
silently turning invalid evidence into an ordinary guess. Distance computations
must also remain finite; overflow cannot produce a named assignment.

Missing, null, and empty references retain the existing guessed default. Valid
finite references, matching/reversed mappings, identical-center ties, and identical
jersey-reference ties retain their existing behavior and confidence rules. No
jersey-distance threshold, model checkpoint, scoring heuristic, or event schema
changed. This creates no new mandatory coach review step.

## Compatibility evidence

A synthetic run of installed OpenCV k-means showed `255.00001525878906` for a
centroid channel built from values no greater than 255 (seven repeated samples).
Rejecting every reference channel strictly above 255 would therefore reject
possible outputs of the existing producer. The new contract checks structure and
finite arithmetic, not a strict integer-pixel range; a boundary-roundoff control
preserves this producer compatibility. No real film or model inference was used.

## Verification

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools \
  ml/.venv/bin/python -m unittest worker.test_shot_events \
  worker.test_possession_events worker.test_possession_color_integrity -v
```

All 65 focused tests pass. Seven new methods cover every reference channel,
nonfinite/non-numeric values, malformed shapes, missing jersey names, genuinely
missing evidence, distance overflow, compatible boundary roundoff, and rejection
before shot classification. Full combined ML/worker discovery passes 657 tests
with network denied and no exclusions. `git diff --check` passes.

## Limits

This is metadata/finite-arithmetic integrity, not color calibration, Lab-gamut
validation, correct jersey recognition, per-event team provenance, or a measured
basketball-accuracy gain. Finite but incorrect references and tracker identity
mixups remain possible. Malformed nonempty references now fail extraction; they
are not repaired or reclassified as valid evidence. Historical artifacts and
cached statistics were not rewritten. No training, inference, real-film decoding,
live worker/database operation, upload, install, or deployment ran.
