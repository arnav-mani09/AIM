# Holder floor evidence must be visible

## Demonstrated boundary failure

`possession.read_holder_colors` samples jersey pixels and an optional patch just
below the player's feet. The floor crop previously forced its top to at most
`image_height - 1`. When the player's feet were at or below the image boundary,
this manufactured a one-row floor sample from the bottom of the image instead
of leaving the unseen floor unavailable.

In a synthetic uniform-image control, that sample duplicated the visible torso
color. `pixel_votes` then treated those jersey pixels as floor: an otherwise
clear Valley pixel vote became `vote=0.0`, `px=0.0`. This is a causal color-input
failure, not an adjudicated basketball event or identity-switch metric.

## Fix and controls

All four floor crop endpoints are now clamped to the actual image bounds. Empty
floor regions remain absent; the last image row is not substituted. A refreshed
run drops a previously stored floor sample before reading the current floor.
Visible torso pixels remain available, since floor evidence is optional.

No jersey thresholds, reference colors, event rules, tracker settings or model
weights change. In-frame floor crops and partially visible floor crops retain
their exact prior pixels. Existing full-batch color validation still rejects
incomplete or invalid torso evidence; this change does not weaken that contract.

## Verification

Four new tests in `ml/tools/test_holder_video_reader.py` reproduce five failing
checks against the previous crop logic. After the fix, all 47 focused holder,
frame-clock, evidence-window and possession-color tests pass. The complete
ML/worker suite passes all 866 tests with network access denied. Fixtures use
in-memory images, mocked captures and existing tiny generated-video controls;
no real footage is decoded and no detector inference runs.

An additional read-only census examined cached holder boxes from both existing
games:

- Mitty: 1,322 cached runs, 1,322 floor samples, zero empty visible floor regions.
- Riordan: 1,622 cached runs, 1,622 floor samples, zero empty visible floor regions.

The source tracks and holder caches retain their SHA-256 hashes after reading.
The ephemeral inventory, indices and hashes are in
`/tmp/aim-holder-floor-cache-census.json`; the four existing input files are
unchanged. The census does not establish which real crops are actually floor.
It shows no instance of this particular empty-region defect in those caches;
no current-game accuracy improvement is claimed. Historical artifacts are not
rewritten, and no replacement film evidence is inferred from missing pixels.

```sh
python3 tools/check_coach_demo.py --suite pipeline
```
