# Holder-film sampling correctness

## Demonstrated failures

`possession.read_holder_colors` supplies time-local jersey evidence to the
rebound/turnover pipeline. Eight focused synthetic tests failed before the first
fix: the OpenCV capture was not explicitly released on success, empty requests,
unreadable input, failed reads or pixel-processing exceptions. Failed frame seeks
and grabs were also ignored: the code advanced its logical frame counter and
could attach a readable image from another position to the requested holder.

Two further crop tests produced three failing subtests before the crop fix.
Negative slice indices could sample an unrelated far-edge region for a torso
outside the image, or discard a valid partly visible torso.

## Bounded changes

- A `finally` block releases the capture on every exit after creation.
- Failed nonzero initial seeks, long-jump seeks and intervening grabs raise
  rather than claiming the requested frame was reached.
- Torso sample bounds are clipped to the actual image. Detector/player boxes,
  thresholds and valid in-image sampling formulas are unchanged.
- The worker's existing failure fallback discards all partially collected color
  fields and continues with tracker-only evidence and lower confidence. A worker
  regression exercises a successful first sample followed by a failed jump.
  No extra coach confirmation step is added.

## Verification

```sh
ml/.venv/bin/python -m unittest ml.tools.test_holder_video_reader \
  worker.test_possession_events -q
```

Ten holder-reader tests cover successful, empty, exceptional, offscreen and
failed-positioning paths. The worker test verifies fallback cleanup and retained
event generation. A local generated 42-second, 10-fps MP4 smoke check compared
torso pixel samples at frames 0, 10 and 400 against an independent sequential
decode: all three matched exactly, covering initial sampling, advancement and a
long seek. The complete three holder records also match the pre-fix implementation
exactly. Combined decoder/detector, shot, possession, make, rebound, assist,
assist-identity and full-game-evaluator compatibility checks pass: **175 tests**.
The ephemeral fixture is
`/tmp/aim-holder-video.u0KVv3/fixture.mp4`.

These are software-correctness checks, not measured basketball accuracy. Successful
OpenCV seek/grab return values do not independently establish native source PTS
alignment for arbitrary codecs, variable-rate film or remote signed URLs. Failed
target reads still skip that sample; this change does not certify complete film
coverage. No real-film inference, labels, thresholds, checkpoints, deployment or
coach workload measurement changed.
