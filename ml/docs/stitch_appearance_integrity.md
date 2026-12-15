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
