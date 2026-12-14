# Prototype jersey crop integrity

The offline jersey-number prototype is not the production detector or a validated
player-identification system. Its crop stage previously ignored failed seeks and
grabs, accepted contradictory decoded clocks, and allowed negative upper slice
indices to include unrelated pixels. Capture handles were never explicitly
released, and failed JPEG encoding was indexed as if it succeeded.

Nine synthetic test methods reproduced 12 failing assertions/subtests and one
error before changes. The fix verifies seek/grab success and the shared decoded
clock contract, clamps every crop endpoint, accepts only successful JPEG encoding,
and releases captures in `finally`. Source FPS is checked before starting workers;
an empty crop selection writes an empty artifact without starting a pool.
Additional controls cover duplicate targets and normal sequential reading.

Run without network or real film:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest ml.tools.test_jersey_crop_integrity -v
```

All 14 tests pass. These checks do not run OCR, inference, training, or real-film
decoding. They establish boundary correctness, not improved jersey accuracy.
Clock rejection is conservative and is not VFR support. Historical crop files
are unchanged. These checks do not certify crop provenance or track identity.

## Detector-coordinate crops on native film

The prototype also used detector-coordinate rectangles directly on native video
pixels. Three synthetic cases (native rasters larger, smaller, and differently
shaped than the track raster) demonstrate wrong pixels or wrong crop dimensions.
Eight missing/malformed coordinate-space cases were also accepted. All 11 new
failing subtests pass after normalizing each verified decoded frame to the
track document's `frame_size`, before cutting crops. Aligned rasters avoid a
resize. Selected crops require positive integer `[width, height]` metadata;
legacy documents without it must be regenerated or independently bound to a
verified coordinate space rather than silently assuming native dimensions.
Empty selections still write an empty artifact without needing that metadata.

This follows the existing player-color reader's coordinate normalization, but
does not establish native video/track identity, camera orientation equivalence,
or real-film OCR performance. Existing crop artifacts are not refreshed.

A generated 160-frame lossless MOV additionally verifies actual OpenCV decoding:
targets 4 and 159 require separate seeks, retain times 0.4 and 15.9 seconds, and
produce exactly the expected resized JPEG bytes. No game footage is accessed.
