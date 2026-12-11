# Seek acceptance before visual evidence

## Demonstrated failure

The point classifier's `three_point.read_at` and offline player color check
ignored the boolean returned by OpenCV's timestamp seek. A capture can reject
a seek but still return its current frame successfully. That unrelated frame
could then be used for court-line geometry or jersey evidence at the requested
shot time.

Seven synthetic tests reproduce four failures against `0135fd6`. They use a
mock capture with rejected seeks and readable stale frames, not real footage.
The positive controls retain successful seeks and the existing failed-read retry.

## Bounded behavior change

- `three_point.read_at` reads only after an accepted seek. The existing one
  reopen/retry also applies to rejected seeks. After two unsuccessful attempts,
  no image is returned; a later readable but unpositioned frame is not accepted.
- `ColorCheck.group` returns unavailable after a rejected seek, without reading
  or classifying the current frame. Its caller retains the existing handling of
  unavailable color evidence; no new identity or confidence heuristic is added.

No geometry thresholds, retry count, team-color thresholds, event outcomes,
or stat aggregation formulas changed. Existing unknown-value publication remains
in place when point-value evidence is unavailable.

## Verification and limits

The seek, geometry, color, and worker-shot suites pass **94 tests** with network
access denied on December 10, 2026:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools ml/.venv/bin/python \
  -m unittest ml.tools.test_video_seek_integrity \
  ml.tools.test_point_geometry_integrity ml.tools.test_player_color_integrity \
  worker.test_shot_events -q
```

No actual film was opened/decoded and no inference, training, installation,
checkpoint changes, live operations, or deployment ran. An accepted OpenCV seek
is not proof of exact source PTS, decoded-frame identity, or video/cache alignment.
This fix rejects an explicit failure signal; it does not establish temporal
parity, adjudicated classification accuracy, or full-game statistical gains.
Diagnostic-only crop-sheet readers are outside this evidence-reader change.

The subsequent combined ML/worker discovery passes **612 tests** under network
denial, retaining the separately run import-isolated safety suite.
