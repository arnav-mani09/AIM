# Bind film analysis and playback to one video stream

## Demonstrated failure

A generated MP4 contains a red first video stream (64 by 32), a blue second
video stream (32 by 64) marked default, and synthetic audio. Before this fix,
the worker probe and OpenCV event reader selected the first stream, but ffmpeg
automatically selected the second stream for detection and proxy generation.
The detector therefore analyzed a different camera and forced it into the first
camera's aspect ratio. This is a reproducible synthetic input-consistency bug,
not evidence of its prevalence in real game uploads.

## Fix

The detector reader and proxy encoder now explicitly map `0:v:0`, matching the
probe's existing first-video policy and the tested OpenCV event reader. Proxy
encoding also explicitly maps optional first audio (`0:a:0?`) when audio exists;
otherwise it remains silent. Explicit video mapping disables automatic audio
selection, so retaining this audio mapping is important.

This is a deterministic binding policy, not selection of the best basketball
angle. It does not combine cameras, change model thresholds, rewrite historical
artifacts, or establish source/proxy timestamp alignment.

## Validation

```sh
ml/.venv/bin/python -m unittest worker.test_video_stream_binding \
  worker.test_film_orientation worker.test_film_probe -v
```

All three new test methods fail before the fix and pass afterward. Together
with metadata and orientation coverage, all 26 focused tests pass. The complete
ML/worker suite passes 683 tests with network access denied.

The integration test generates a tiny two-camera clip locally, checks actual
detector-reader and OpenCV frame geometry/color, executes proxy encoding with
fake local storage, and verifies the proxy retains the first camera and audio.
It skips when ffmpeg/ffprobe are unavailable. No real film, detector inference,
training, cloud storage, or paid APIs are used. Remote codec compatibility and
deployed pipeline behavior remain release smoke-test requirements; these tests
do not measure basketball accuracy.
