# Film segment and clip range integrity

## Demonstrated failures

Manual segment creation checked only that the end followed the start. It accepted
negative starts, intervals beyond a known film duration, coerced boolean/string
bounds, and values outside PostgreSQL's integer range. Historical invalid segments
could then be published as clips. Source-backed clip playback signed the full film
without checking whether the clip's requested range was usable.

Clip-stat hydration trusted existing possession links after checking game scope,
but did not recheck current overlap or possession interval validity. Thus stale
same-game links could inflate displayed touch counts. A clip extending beyond its
known source duration could also receive links and summaries.

Six initial route/stat tests produced 19 failed assertions/subtests against the
previous code; valid full-duration and unknown-duration controls passed. Nine new
test methods now cover the route/stat regressions and the shared range contract.

## Shared contract and behavior

`app.services.film_ranges.valid_film_range` accepts integer, nonnegative, strictly
ordered intervals within PostgreSQL's supported integer range. If the source
duration is known, the end must not exceed it. An end exactly at the duration is
valid. Unknown duration does not force a coach to review or enter metadata.
Optional gateway suggestions reuse this same stored-range predicate after their
existing normalization and input checks.

- New segment bounds are strict integer fields. Negative, oversized, boolean,
  string, and fractional request values return validation HTTP 422 without writes.
- Existing reversed/empty request intervals retain HTTP 400 `End must be after
  start`. Beyond-duration requests return HTTP 400 `Segment must be within the
  film duration`.
- Publishing revalidates persisted segment bounds against the selected source,
  rejecting unusable historical rows with HTTP 400 before creating a clip.
- Source-backed clip playback rejects invalid ranges with the existing safe
  HTTP 404 `Clip video not found`, without requesting a signed storage link.
- Stat linking and hydration abstain for invalid clip ranges, including intervals
  beyond a known source duration. Relinking clears existing invalid links.
- Hydration rechecks positive possession intervals and actual half-open overlap
  (`possession.end > clip.start` and `possession.start < clip.end`). Stale links that
  merely touch a boundary, no longer overlap, or contain invalid intervals do not
  contribute to summaries. Hydration does not modify saved links.

Standalone uploaded clips remain playable without film-range metadata. Existing
team/game/source authorization remains unchanged. No schema migration, mandatory
review gate, frontend API shape, scoring formula, or model threshold changed.

## Verification

```sh
cd backend
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m unittest \
  tests.test_clip_boundaries -v
```

The focused module passes 23 tests. New cases exercise actual FastAPI routes and
temporary SQLite persistence, plus pure range controls. Storage signing is mocked;
the invalid-playback cases verify no signing occurs. Full backend discovery passes
493 tests with network denied. No live database, storage, network, migration,
upload, inference, training, or deployment is involved.

## Limits

Known duration is existing stored metadata, not a new decode or source-PTS proof.
Unknown duration cannot establish that an interval lies inside the actual film.
Range validity does not establish correct basketball attribution or alignment
between a game's possession timeline and a particular source film. This change
does not repair historical rows, make clip publication idempotent, or impose
temporal access restrictions on the underlying full-film signed URL. PostgreSQL
runtime/concurrency and live player behavior remain unverified.
