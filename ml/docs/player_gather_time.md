# Preserve timestamp-zero gather evidence

## Demonstrated failure

`player_stats.find_shooter` treated `take: 0.0` as absent because its evidence
window and color-check timestamp used truthiness rather than a null check.
For a synthetic FG at two seconds, a player holding the ball at zero seconds
was therefore skipped in favor of a different player holding it at one second.
Changing the gather from `0.0` to `0.01` selected the first player again.

An explicit gather-track candidate could also be checked against that track's
later box: the track was retained, but the color evidence was read from the
wrong time/location. This matters for clips whose usable evidence starts at
timestamp zero, not just full-game films with long warmup sections.

## Minimal fix

The gather timestamp is read once and preserved whenever it is not `None`.
Both the existing evidence window and the existing box/color lookup now use
that value, including zero. Missing/null gathers retain the shot-relative
fallback, positive gathers retain their existing window, and free-throw timing
is unchanged. No thresholds, team/identity heuristics, artifact joins or point
values are changed.

This affects offline player attribution, not an enabled production jersey/OCR
feature. It does not establish improved real-film identity accuracy.

## Verification

Six synthetic test methods reproduce three failing checks before the fix.
They exercise actual nearest-ball selection and track-box lookup, zero integer
and float timestamps, color-check arguments, positive and absent gathers,
free throws and input preservation. No video is acquired or decoded.

```sh
python3 tools/check_coach_demo.py --suite pipeline
```

Film, weights, labels and frozen artifacts are unchanged. Model inference,
training and live operations were not performed.

All 889 ML/worker tests pass network-denied. A separate track-only comparison
against the parent source produces exactly equal attribution rows for the
existing Mitty and Riordan caches; the nine bound track/split/three-point/roster
and game-configuration inputs retain their hashes. The comparison acquires no
video and writes no game artifacts. It is regression evidence on development
data, not independent accuracy evaluation. The ephemeral comparison is saved
at `/tmp/aim-player-gather-cache-comparison.json`.
