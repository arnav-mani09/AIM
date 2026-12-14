# Reject inconsistent clocks in point-value and player-color seeks

## Reproduction

The generated variable-rate red/blue MOV in `holder_frame_clock_integrity.md`
also demonstrates incorrect successful millisecond seeks: asking OpenCV for
0.4 seconds returns the red frame at 0.1 seconds, not the blue frame at 0.4.
Both `three_point.read_at` and `player_stats.ColorCheck.group` previously used
that returned image without checking the reported source clock.

## Fix

`video_clock.py` centralizes the existing holder-clock consistency contract.
For seek readers, the last decoded frame index is `CAP_PROP_POS_FRAMES - 1`.
Its reported timestamp must agree with that native index and FPS within the
same one-millisecond reporting allowance and 1e-9 relative tolerance. Missing,
nonfinite, negative, boolean and fractional-index metadata is rejected.
The decoded time must also be within half a native frame period plus the same
one-millisecond reporting allowance of the requested seek time. A self-consistent
clock cannot thereby excuse a successful seek that actually returns a stale frame.

The point-value reader retains its bounded reopen-and-retry behavior; two
inconsistent reads return no frame. Existing classification behavior consequently
keeps that basket but leaves its point value `fg_unknown`, rather than measuring
court lines on the wrong frame. A regression exercises the actual classifier
and worker adapter: the old path publishes `fg3`; the new path retains the made
basket with unavailable exact points. This is synthetic integrity evidence,
not a claim that this particular synthetic shot was actually a two or a three.

The player-color reader returns unavailable color before torso extraction.
This does not prohibit all tracker-based identity attribution: existing caller
fallbacks remain unchanged. Holder sampling uses the same shared contract, and
the events worker image explicitly includes the new dependency.

## Validation

```sh
PYTHONPATH=ml/tools ml/.venv/bin/python -m unittest \
  test_seek_frame_clock test_video_clock -v
```

All 15 new focused methods pass. Replacing only the two changed seek consumers
with their `8f345d0` implementations yields seven assertion failures across the
six consumer methods, including subtests, with no dependency errors. Separate
existing seek, color, holder and worker controls also pass.
The full ML/worker suite passes 708 tests; the focused backend import, preflight,
processing and worker-result suites pass 166 tests. All run with network denied.
Clean package imports also pass without relying on a tools-directory PYTHONPATH.

The generated VFR fixture reproduces both bad reads. Actual H.264 constant-rate
fixtures at 24, 25, 30, 30000/1001 and 60000/1001 FPS retain point-value frames
and clear player colors at multiple requested times. Core tests cover malformed
clock values, roundoff, last-versus-next frame indexing and the worker image's
local-file declaration.

## Limits

This checks contradictions in the reported native clock and bounds decoded
time against the request; it does not establish source-PTS correspondence,
detect every VFR stream, or replace average-FPS indexing. Timestamp-aware
sampling remains the proper next media-timebase improvement. Unusable metadata
can increase conservative fallback; deployment-specific OpenCV behavior and
real-film frequency are unmeasured. Existing caches are not rewritten.

No real film, inference, training, remote storage or paid services are used.
Passing synthetic tests is not a basketball-accuracy improvement measurement.
