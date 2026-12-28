# Bounded unique possession-evaluation sampling

`possession_eval.sample_moments` previously returned the same rounded timestamp
multiple times and could loop forever when a window lacked eligible moments.
NaN/infinite motion could also pass its eligibility comparison. A rounded draw
could fall outside its original window.

The sampler now requires unique eligible timestamps, finite motion, finite
ordered window bounds and a nonnegative integer request. It preserves the same
seeded uniform draws, one-decimal quantization, existing shot/halftime exclusions,
player-count threshold and motion threshold. A zero request returns immediately.

At most `max(1000, n * 100)` draws are attempted. Failure raises `ValueError`
containing found/requested counts and attempts instead of returning duplicates
or hanging. This budget is not exhaustive search: rejection does not prove there
are no eligible moments. For sparse footage, inspect the window/evidence or
reduce the request; do not fabricate labels or weaken thresholds automatically.
Seeds can produce different selected lists where earlier results contained
duplicates or invalid evidence. Existing labels are not rewritten by this change.

Nine synthetic test methods reproduced 13 failed checks before the change and
pass afterward. A sentinel bounded the old endless-loop repro so the test itself
did not hang. The independent review also verified complete sampling of the
three quantized candidates in `[0.0, 0.2]`. No footage, existing label files,
inference or sampling of real games was used for this fix.

```sh
PYTHONPATH=ml/tools ml/.venv/bin/python -m unittest test_possession_moment_sampling -v
```

These tests establish evaluation-tool correctness, not basketball accuracy.
