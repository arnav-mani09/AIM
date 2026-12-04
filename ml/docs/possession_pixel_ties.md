# Exact ties are not possession color evidence

December 3, 2026. This is a bounded correctness change, not a new basketball
threshold, detector run, training result, or measured accuracy improvement.

## Reproduction

`possession.pixel_votes` assigns torso samples to their nearest team, shadow,
or floor reference in weighted Lab space. Previously `argmin` resolved equal
distances by class order. A pixel equally close to both teams became a Valley
vote; a pixel tied between a team and shadow/floor could also become a team
vote. Those ties increased both the signed team vote and supporting-pixel
share despite providing no distinguishing evidence.

Nine synthetic regression methods cover identical team references, exact team
midpoints, reference swapping, shadow/floor ties, mixed support, unique/near-tied
colors, empty samples, input preservation, and real rebound-reducer controls.
Against the pre-fix function, six assertions fail. In the integrated synthetic
rebound example, an ambiguous midpoint pixel previously established observed
Valley control and track credit. With the correction, the existing reducer
retains an unresolved event without claiming the player's identity. The
unique-color observed-control example is preserved.

Before-fix output: `/tmp/aim-pixel-ties-before-full.log`. Reproduction loaded
only the old function from git into the tests; no shared source was reverted.

## Minimal change

Keep the existing distances, color weights, sampled pixels, thresholds, and
rounding. Count a sample for a team only when exactly one reference has the
minimum distance. Ties cast no team vote but remain in the full pixel-count
denominator, just like other samples that provide no team evidence. Exact
ties only are excluded: no new near-tie tolerance or identity substitution is
introduced. No coach action, confirmation gate, or labeling work is added.

## Cached-data and regression validation

A no-decoding replay recomputed votes from the cached raw holder samples,
then ran the complete existing `run_v2` possession rules with the old and new
functions on identical inputs. It used the configured team mapping, not a
substitute mapping. Previously derived vote/team/certainty fields were removed
before each run. Captures and socket connections were prohibited.

- Mitty: all 1,322 holder vote/support results are unchanged; timelines and
  all 106 events are identical.
- Riordan: all 1,622 holder vote/support results are unchanged; timelines and
  all 124 events are identical.
- All eight cached input files plus the game configuration retain their
  hashes. Source hashes, baseline commit, output counts and differences are
  recorded in `/tmp/aim-pixel-ties-cache.json`; stdout is in
  `/tmp/aim-pixel-ties-cache.log`.

This establishes no real-game gain on those fixtures. They are development
data, not untouched holdouts, and the experiment did not rerun detector or
holder-color extraction. The synthetic failures establish the tie-handling
defect; they do not establish its frequency in real footage.

Focused reproduction:

```sh
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -m unittest \
  ml.tools.test_possession_pixel_votes ml.tools.test_rebounds \
  worker.test_possession_events worker.test_possession_color_integrity -q
```

All 53 focused tests pass. The broad worker/ML suite passes 493 tests with
socket connections forbidden; the seven existing import-isolated rescan-safety
tests pass separately (500 total). Broad log: `/tmp/aim-pixel-ties-full.log`.
Assists/steals remain hidden. No film opening/decoding, inference, network
service, installs, artifact refresh, deployment, or live database is involved.
