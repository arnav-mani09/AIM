# Contested-holder observation windows

December 7, 2026. `possession.contested_share` now selects existing observations
by their stored timestamps in the inclusive hold window, using the existing
`shot_split.frames_between` helper. It no longer converts hold endpoints into
absolute array indices with rounded nominal frame-rate arithmetic.

## Demonstrated defect

The old loop could include observations before/after a fractional hold, use
later observations after a missing sample shifted array indices, or find no
observations in a time-offset document. Eight synthetic test methods produce
six assertion failures against the old implementation. Exact 10/50-fps grid
endpoints, missing-ball handling, referee filtering, and input non-mutation
remain covered by passing controls.

An integrated synthetic example makes the attribution consequence explicit:
four disputed observations among seven in-window ball observations should
give `4/7` contested share. The old loop included two outside clear frames,
giving `4/9`, below the existing 0.5 contested-control threshold. The actual
rebound reducer then published observed control with track credit. Correctly
selecting the seven observations retains an uncertain touch event without
claiming the player's identity. The threshold and reducer are unchanged.
Pre-fix evidence: `/tmp/aim-contested-before.log` and
`/tmp/aim-contested-control-before.json`.

## Verification

```sh
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -m unittest \
  ml.tools.test_contested_evidence ml.tools.test_evidence_windows \
  ml.tools.test_rebounds ml.tools.test_possession_pixel_votes \
  worker.test_possession_events worker.test_possession_color_integrity -q
```

All 80 focused tests pass. Broad worker/ML discovery passes 501 tests with
socket connections forbidden; seven existing rescan-safety tests pass in a
separate interpreter because of their import-isolation requirement (508
total). Broad output: `/tmp/aim-contested-full.log`.

A same-input cached replay compares the old/new share function directly for
every holder and through the full existing `run_v2` rules. All 1,322 Mitty and
1,622 Riordan shares are identical; their full timelines and respective 106
and 124 events are also identical. Eight input files plus the shared game
configuration retain their hashes. Baseline commit, current source hash,
input hashes and equality results: `/tmp/aim-contested-cache.json`.

These games remain development fixtures. No real-game accuracy improvement,
holdout result, new-frame observation or corrected player attribution is
claimed. No inference, film opening/decoding, threshold changes, new coach
review, installs, live database operation, or deployment is involved.
Assists and steals remain hidden.
