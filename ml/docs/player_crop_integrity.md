# Player attribution diagnostic crop integrity

## Scope

The optional `player_stats.py --check --video` contact sheet is diagnostic evidence,
not a required coach review step. This change does not alter player attribution,
shot values, model inference, thresholds, or published basketball statistics.

## Reproduced failures

Seven synthetic regression methods fail against the previous `crops` implementation:

- Successful and failed renders never release their video capture.
- A rejected seek still reads and publishes a potentially unrelated frame.
- Failed reads remain in the returned list despite producing no tile.
- Skipping an early frame offsets tile numbers relative to printed checks.
- Clipped crops use the requested width rather than actual pixel dimensions to
  locate the shooter rectangle.
- A false image-write result is reported as success.

The seven-method before-source replay extracts the original function from git and
removes only the new `frame_size` keyword at the call boundary. All seven fail by
assertion, without real film access or output writes.

## Changes

`crops` now requires validated tracks-space `frame_size`; its sole CLI caller reads
this metadata from the selected tracks document. Decoded frames are resized into
that space before cropping, matching the existing attribution color reader.
Rejected seeks and failed reads produce no tile. Returned records and visible tile
indices describe only successfully rendered crops. The capture is released in a
`finally` block, including on rendering exceptions. Overlay scaling uses actual
clipped dimensions, with crop endpoints bounded to the image.

Empty selections avoid acquiring a capture. An empty rendered result reports that
no sheet was written. An unsuccessful `imwrite` raises `OSError` rather than letting
the CLI announce success. Sampling uses a local random generator and no longer
changes the process-wide random state.

## Validation

All 11 focused tests pass using mocked captures/writes and in-memory pixels:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools \
  ml/.venv/bin/python -m unittest ml/tools/test_player_crop_integrity.py -v
```

Controls cover aligned output, a two-times larger source frame with exact rendered
pixel equivalence, invalid metadata before acquisition, empty selections, preserved
global random state, and the seven reproduced failure cases. The combined ML and
worker discovery suite passes 635 tests with network denied and no exclusions.
Whitespace validation passes with `git diff --check`.

## Limits

An accepted OpenCV seek does not prove exact source PTS or film identity. Resizing
assumes the tracks and source have the same field of view; differently cropped
sources are not registered. Existing stale sheet files are not removed when there
are no renderable crops. Writing is not atomic, and failure does not guarantee
preservation of a previous output file. No real footage was decoded, no new model
inference ran, and no measured basketball accuracy improvement is claimed.
