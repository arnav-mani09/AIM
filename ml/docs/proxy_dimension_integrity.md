# Preserve odd-sized video during proxy encoding

## Reproduction and fix

A generated valid MOV with a PNG video stream at 65 by 33 pixels passes the
worker probe but previously fails H.264 proxy encoding: `width not divisible
by 2`. The worker preserves smaller films without scaling; its required
`yuv420p` encoder needs both dimensions even. Odd-height inputs fail too.

Small odd-sized inputs now receive only the minimum right/bottom black padding
needed for even dimensions, at most one pixel on either axis. They are not
cropped or rescaled. Small even-sized inputs retain their existing no-filter
path. Inputs taller than 720 retain the existing `scale=-2:720` path, which
already produces even dimensions. Display-oriented source dimensions remain
unchanged in the result; the detector still analyzes the original source.

## Validation

```sh
ml/.venv/bin/python -m unittest worker.test_proxy_dimensions \
  worker.test_video_stream_binding worker.test_film_orientation \
  worker.test_film_probe -v
```

All 30 focused tests pass. Before the source change, the four new methods
produce four assertion failures and three real encoding errors across their
subtests. Actual integration generates MOVs sized 65x33, 64x33 and 65x32,
executes worker proxy/thumbnail encoding with fake local storage, decodes the
saved proxy, and verifies even output geometry, retained source metadata and
nonempty thumbnails. Integration skips if ffmpeg/ffprobe are unavailable.

The complete ML/worker suite passes 687 tests with network access denied.
This establishes local encoding compatibility, not real-film prevalence,
basketball accuracy, remote codec parity or deployed success. No game film,
inference, training or cloud storage is used. If a padded proxy is later used
as event-analysis fallback, the existing resize-to-track-size behavior remains;
no pixel-identical source/proxy claim is made.
