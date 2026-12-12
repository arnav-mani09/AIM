# Reproducible detector reporting cutoffs

## Reproduction

The detector report searched a NumPy floating-point range, then rounded the chosen
cutoff to two decimals for serialization and mistake-sheet matching. Those were
not always the same comparison boundary. For example, the search used
`0.35000000000000003` while the saved cutoff was `0.35`.

With one true prediction scoring `0.9` and one false prediction scoring `0.35`, the
old search excluded the false prediction and reported precision `1.0` at cutoff
`0.35`. Replaying that saved cutoff included the false prediction and yielded
precision `0.5`. Exact-boundary true predictions could also be excluded, preventing
the search from finding the best point on its own declared grid.

Two new synthetic CLI tests reproduce eight failing checks against the prior
implementation: seven exact-score boundary cases and one saved-cutoff replay.

## Change

Construct each cutoff from integer hundredths (`5 / 100`, `10 / 100`, through
`95 / 100`) rather than accumulating a floating-point step. The search, serialized
report, and mistake-sheet matching now use the same numeric cutoff. The 19 intended
thresholds, inclusive `>=` rule, F1 selection, tie policy, IoU matching, class
meanings, and rim subgroup logic remain unchanged. This is not threshold tuning.

## Validation

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools \
  ml/.venv/bin/python -m unittest test_detector_report_integrity \
  test_local_detector_baseline test_detector_resolution_eval -v
```

All 25 focused tests pass. The new boundary test covers all 19 declared grid
points; the second test independently recomputes precision/recall from the saved
cutoff. Fixtures use temporary synthetic COCO/prediction JSON and mocked image
reads/writes. Existing subgroup and matching controls remain green. Full combined
ML/worker discovery passes 650 tests with network denied and no exclusions.

No historical artifacts were regenerated, and no inference, real image decoding,
training, or threshold changes were performed. This establishes reporting
consistency, not model accuracy or generalization. The report still selects its
cutoffs on the same labeled development frames and is not an independent
fixed-threshold holdout evaluation.
