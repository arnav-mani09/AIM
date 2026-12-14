# Reject holder-color evidence from an inconsistent source clock

## Demonstrated failure

A tiny generated MOV has frame timestamps 0.0, 0.1, 0.2, 0.3, 0.4, 1.4, 2.4
and 3.4 seconds. The first four frames are red and the last four blue. OpenCV
reports average FPS of approximately 2.286. For a hold at 0.4 seconds, the
existing average-FPS index calculation selects frame 1, whose actual timestamp
is 0.1 seconds and whose jersey pixels are red. The detector's 10-FPS ffmpeg
reader instead sees blue at that observation. Both readers succeed, so this
previously reached possession analysis as apparently valid film color evidence.

This is a reproducible synthetic timing/color mismatch, not a measured real-game
identity switch, possession error rate, or basketball-accuracy result.

## Bounded fix

After a successful holder-frame read, verify OpenCV's reported source timestamp
against the native frame index and FPS used to select that frame. Reject missing,
negative, nonfinite or inconsistent timestamps before cropping or publishing
colors. The comparison allows one millisecond of timestamp-reporting roundoff
plus a relative tolerance of 1e-9. This is a decoder-clock consistency check,
not a basketball decision threshold.

On rejection, the capture is still released. The existing worker boundary
discards any earlier partial color samples and uses its tracker-only possession
fallback with reduced confidence and `film_read: false`. It does not drop shots,
invent colors, suppress events, or expose private source paths in error output.
Offline direct callers receive the read failure rather than contaminated colors.

This does **not** add a timestamp-aware VFR reader or prove complete timebase
alignment. It detects contradictions at sampled frames only; some variable-rate
streams can coincide with the assumed grid at those samples. OpenCV backends
that cannot report usable timestamps now fall back conservatively. Dedicated
source-PTS sampling, historical color caches, and source/proxy alignment remain
separate work; no whole-pipeline VFR-support claim is made. The subsequent
point-value/player-color seek guard is documented in `seek_frame_clock_integrity.md`.

## Validation

```sh
PYTHONPATH=ml/tools ml/.venv/bin/python -m unittest \
  test_holder_frame_clock test_holder_video_reader \
  worker.test_possession_color_integrity worker.test_possession_events -v
```

The six new methods (including the worker fallback regression) produce seven
assertion failures against `69317cf`'s reader, with no dependency errors. The
complete ML/worker suite passes 693 tests with network access denied.

Actual generated H.264 constant-rate controls at 24, 25, 30, 30000/1001 and
60000/1001 FPS preserve film colors at multiple timestamps, including a long
seek. The VFR fixture verifies its red 0.1-second and blue 0.4-second frames
before exercising the rejection. Mock controls cover unavailable/invalid clocks,
submillisecond reporting roundoff, cleanup and worker confidence fallback.
Existing seek-failure fixtures now explicitly report their synthetic source
timestamps rather than returning the FPS value for every capture property.

No game footage, detector inference, training, storage, live services or paid
APIs are used. Generated codec fixtures are temporary. Remote OpenCV behavior
and the frequency/cost of conservative fallback remain unmeasured release checks.
