# Bind detector geometry to displayed film orientation

## Reproduction

A generated two-frame H.264 clip has coded dimensions 64 by 32. After remuxing
with a 90-degree display matrix, the installed OpenCV decoder returns frames
32 pixels wide by 64 high. The worker's previous `_probe` still reported 64 by
32. `vision.read_frames` uses those dimensions to select its output size, so the
detector pipeline forced an already-rotated frame into the wrong aspect ratio.
This is a concrete synthetic geometry mismatch, not a measured real-game error.

## Fix

The shared worker probe explicitly requests stream rotation side data and the
legacy rotation tag. It reports display-oriented dimensions: quarter turns swap
width and height; identity and half turns preserve them. Equivalent matrix/tag
values do not double-rotate. The actual decoder still performs orientation;
the worker does not apply a second image rotation.

Conflicting, malformed, nonfinite and non-cardinal rotation metadata is rejected
rather than assigning unproven geometry. This deliberately supports multiples
of 90 degrees only; arbitrary-angle display matrices are not supported. No
rotation metadata preserves the existing dimensions. Duration/audio behavior,
detector thresholds, checkpoints, FPS and classification rules are unchanged.

Both proxy scaling and detector sizing consume the same normalized metadata.
The worker's `source_width` and `source_height` consequently describe displayed
dimensions for rotated sources, rather than their encoded raster dimensions.
It does not rewrite existing stored uploads, tracks, model outputs or artifacts.

## Tests

```sh
ml/.venv/bin/python -m unittest worker.test_film_orientation worker.test_film_probe -v
```

All 23 focused tests pass. The nine orientation test methods produce 28 failing
assertions against the previous worker (`b83cd4e`), including subtests. They cover
quarter/half turns, negative/equivalent rotations, legacy tags, conflicting and
invalid evidence, and explicit ffprobe field selection.

The integration method generates a 0.2-second synthetic clip, remuxes display
rotations 0, 90, -90, 180 and 270, and compares actual OpenCV output dimensions
with the worker probe and actual ffmpeg detector-frame reader. It passes locally.
It is skipped when ffmpeg/ffprobe or the fixture-creation rotation option is
unavailable. The other orientation checks remain synthetic metadata tests.

The full ML/worker suite passes 680 tests with network access denied. No real
game film, detector inference, training, remote storage or paid API is used.
This demonstrates geometry correctness in the tested local codec environment,
not a basketball-accuracy gain or equivalence with deployed codecs. Remote
worker deployment and a source/proxy orientation smoke check remain release
steps. Multi-video-stream selection is addressed separately in
`video_stream_binding.md`; source/proxy timestamp alignment remains unverified.
