# Detector configuration integrity

## Demonstrated failure

`worker/vision.py` previously flushed pending frames only when their count equaled
`batch_size`. Zero, negative, fractional, string, or missing batch sizes could
therefore accumulate an entire film and submit it as one final batch instead of
keeping inference memory bounded. Boolean values silently behaved as integers.

Invalid rates, class cutoffs, activation thresholds and dimensions also reached
model loading, tracking or decoder setup. An empty cutoff dictionary silently
selected defaults, and a sufficiently narrow raster rounded to zero width.

## Fix

Validate positive integer sampling/batch sizes, nonempty integer output geometry,
exact four-class cutoff keys and finite nonboolean probabilities before model
loading or frame decoding. Direct decoder calls validate rates before spawning
ffmpeg. Copy accepted cutoff mappings to keep a caller mutation from changing
thresholds during the run. Defaults, accepted thresholds, NMS and valid output
geometry remain unchanged; no arbitrary upper batch/rate limit is introduced.

## Verification

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
  ml/.venv/bin/python -m unittest worker.test_detector_configuration -v
```

All 11 focused tests pass. Running those tests with the original `vision.py`
loaded from Git produced 72 failed assertions/subtests and four errors. The
zero-batch regression uses five synthetic observations and a fake model: the
original accepts the unbounded final batch, while the fix rejects configuration
before any model forward call. The valid control still forwards batches of
2, 2, and 1 and preserves the existing frame times and default postprocess cutoffs.
Threshold endpoints zero/one and normal video resolutions remain supported.

The combined ML/worker suite passes 844 tests with network access denied. Model
forwards in the new tests are mocks; no checkpoint inference, training, real film
decoding, installations, private data writes or live operations were performed.
This establishes configuration and memory-batching correctness, not a measured
basketball accuracy gain, GPU memory limit or deployment compatibility.
