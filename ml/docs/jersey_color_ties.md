# Degenerate jersey-color evidence

Local correctness follow-up, December 3, 2026. No inference, film decoding,
training, model-threshold tuning, or live operation is involved.

## Demonstrated failures

`worker.vision.color_groups` can receive multiple sufficiently sampled tracks
whose median Lab colors are identical. OpenCV still returns two identical
cluster centers. The previous acceptance rule compared each track's distance
advantage with one quarter of the center separation. With zero separation,
`0 >= 0` assigned every track to group zero, including a differently colored
track with too few samples to establish a second cluster.

`worker.shot_events.group_names` also treated exactly equal costs for the two
possible team mappings as a known assignment. Identical cluster centers or
identical coach-supplied jersey references produce this tie. The deterministic
mapping remained useful as a fallback, but its `guessed=False` flag incorrectly
allowed the existing team confidence to reach 0.95 rather than the guessed
0.5. These values are heuristic confidence, not calibrated probabilities.

Seven new synthetic test methods produced five assertion failures before the
fix; the two distinct-color controls already passed. Before-fix output is in
`/tmp/aim-color-evidence-before.log`.

## Changes

- Zero-separation fitted centers now return the existing insufficient-evidence
  shape: empty centers and every track marked `unsure`.
- An exact mapping-cost tie retains the existing deterministic Valley/Opponent
  fallback but marks the mapping guessed. No different team is substituted.
- Distinct-center clustering, non-tied mappings, sample minimums, color
  weighting, tracker settings, and confidence thresholds are unchanged.

This deliberately addresses exact degeneracy only. Near-equal centers and
near-tied costs are not reclassified with an unvalidated new tolerance. It
does not repair historical track artifacts or establish shooter identity.
The empty-center result already occurs when too few tracks have enough color
samples. Downstream possession extraction can therefore remain unavailable
rather than fabricate a two-team color basis; this patch does not introduce
new fallback team identities for that existing insufficient-evidence state.

## Validation

```sh
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -m unittest \
  worker.test_vision worker.test_shot_events \
  worker.test_jersey_mapping_isolation worker.test_possession_events \
  worker.test_possession_color_integrity worker.test_timebase \
  ml.tools.test_point_geometry_integrity -q
```

The focused suite passes 119 tests. The broad worker/ML suite passes 484 tests
with socket connections forbidden; seven rescan-safety tests pass separately
because their import-isolation assertion is incompatible with combined
discovery. These totals include the separate shooter-mask bounds fix.

A same-input, no-film worker replay compared the old and new mapping functions
on both cached development games. Mitty's 214 and Riordan's 269 events, box
scores, and all other non-timing output are identical. Possession wall-clock
timings were explicitly excluded from equality, not treated as predictions.
All 113 cache-family/config input hashes remain unchanged. Report and log:
`/tmp/aim-color-evidence-cache.json` and `/tmp/aim-color-evidence-cache.log`.
This replay does not re-run detector clustering or establish whole-detector
parity, generalization, or an accuracy improvement. No extra coach review is
required, and assists/steals remain hidden.
