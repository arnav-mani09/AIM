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

All 11 tests pass. These checks do not run OCR, inference, training, or real-film
decoding. They establish boundary correctness, not improved jersey accuracy.
Clock rejection is conservative and is not VFR support. Historical crop files
are unchanged. Native-versus-track coordinate scaling still requires separate
validation; this patch does not certify crop provenance or track identity.
