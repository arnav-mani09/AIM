# Offline stitching appearance extraction integrity

Fresh histogram extraction used detector coordinates directly on decoded source
film, even if source and detector rasters differed. It also allowed negative
upper crop bounds to select unrelated pixels through NumPy negative indexing,
never released video captures, and left loaded NPZ files open. An empty endpoint
selection opened film and then raised at `max()`. Zero FPS silently selected a
30-FPS default; negative/nonfinite rates were not safely rejected.

Changes are limited to `stitch_tracks.appearance`:

- Require a positive integer detector `frame_size`, then normalize each decoded
  image to that coordinate system before cropping.
- Keep the existing 20% side trim, clamp all crop endpoints, and skip inverted
  or empty regions rather than sampling neighboring pixels.
- Reject invalid video rates instead of inventing a source timebase.
- Release captures in `finally` and close loaded NPZ files with their context
  manager. Empty endpoint selections return without opening film.

Ten in-memory tests produced 18 assertion/subtest failures and one empty-input
error against the previous implementation. The in-bounds native-size histogram
control already passed. After fixes, all ten pass, using mocked capture objects,
synthetic rasters and temporary synthetic caches:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest ml.tools.test_stitch_appearance_integrity -v
```

These changes do not alter appearance-distance thresholds, candidate scoring,
or the tracker. They do not prove correct source-film identity, sample-to-source
PTS alignment, complete decoding, or accurate reidentification. Existing caches
are not hash-bound to their source/track document; loading one still does not
revalidate its original extraction. Fresh raster validation is not retrospective
cache certification, and no private caches were regenerated here. Short reads
can still leave partial appearance coverage under the existing optional-evidence
policy. No real film, inference, training, network calls, or accuracy evaluation
was used.

## Decoded-frame clock guard

The loop's requested ordinal alone did not prove that `retrieve()` supplied that
frame. Fresh histogram extraction now uses the shared conservative OpenCV clock
guard: decoded frame index, timestamp and FPS must agree, and the timestamp must
match the requested native-grid time. Inconsistent, unavailable, or consistently
wrong-frame clocks yield no histogram for that observation. Existing caches
still bypass fresh decoding and are not retrospectively clock-certified.

Three new synthetic checks fail against the previous implementation, which
published histograms for each wrong/unknown clock. They pass with the guard;
an additional positive control confirms a valid later probe still decodes through
the expected native frame. All 14 appearance tests pass. This is conservative
constant-frame-rate evidence validation, not VFR support, source-film identity
proof, or completeness assurance. The existing optional-appearance matching
policy is unchanged when histograms are unavailable.

Two generated-video integration controls additionally exercise actual FFmpeg
encoding and OpenCV decoding, without game footage. Distinct constant-rate
frames at .4/.8 seconds reproduce the exact expected resized histogram inputs;
a variable-rate fixture cannot publish grid-mismatched pixels. All 16 appearance
tests pass. These small codec fixtures do not establish compatibility with every
container, source PTS layout, rotation, or camera format.
