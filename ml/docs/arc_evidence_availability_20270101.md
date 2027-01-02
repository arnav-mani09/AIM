# Missing arc support must not abort classification — January 1

## Actual cached-video reproduction

The cached candidate-G native-rate jumper (recording 485–493, 20 sampled FPS)
was previously evaluated without film, intentionally leaving its field-goal
value unresolved. Supplying its matching eight-second video to actual
`build_events` reproduces `three_point = "failed: IndexError"`. The direct
classifier traceback reaches `np.percentile(on[on > 0], 97)` in `fit_arc` with
an empty input.

The classifier requires at least four accumulated takeoff-frame observations
covering a map pixel. This clip has only one eligible attempt; no pixel meets
that threshold. Covered response is empty, which means **no supported arc**,
not an internal batch failure. A sparse basket or blank line response can
also trigger this path and discard otherwise valid staged classifications.
This demonstrates an actual development-clip failure, not its full-game rate.

## Correction

`fit_arc` returns `None` for absent positive covered evidence, nonfinite floor
response, or no positively supported fitted ellipse. It no longer takes a
percentile of an empty array or returns an unusable `(None, score)` ellipse.
No positive-contrast cutoff, four-observation coverage rule, search range,
point threshold, checkpoint or detector sampling setting is changed.

The classifier omits unavailable arcs and keeps affected shots as `fg_unknown`
with `arc_source = "unavailable arc"`, leaving margin and court location unset.
An unsupported basket cannot invalidate a different basket's supported point
calls. A failed optional mirrored refit preserves its existing supported fit
instead of replacing it with missing geometry. `arc_radius(None, ...)` is also
explicitly unavailable. Unexpected implementation exceptions still retain the
existing batch-rollback behavior; they are not silently swallowed.

The existing mirrored search remains available even when a basket's initial
fit is unavailable: another supported basket may provide a search center, but
the weak basket must still produce its own positive covered line evidence.
Mirroring alone never supplies an arc without evidence.

## Verified outcome and limits

The same hash-bound cached clip now completes classification without an
exception. It preserves the made basket at 3.7, leaves its value unknown, and
records takeoff 3.65 with unavailable arc evidence. **No two/three accuracy gain
is claimed:** the clip still lacks adequate arc coverage, and its previously
demonstrated wrong-team attribution and unknown player remain unresolved.
Exact team points stay null rather than becoming an invented two or three.

The worker summary now says “field goals with unresolved point values” rather
than “field goals without a takeoff”: the count includes unavailable arcs even
when a takeoff exists. A worker regression preserves the observed takeoff and
the other basket's resolved value while checking the corrected summary. It
fails against the original wording. No event schema or scoring rule changes.

Thirteen new synthetic tests cover empty/zero/uncaptured/above-floor/nonfinite
responses, absent and unsupported ellipses, a supported positive ellipse,
actual single-takeoff fitter integration, mixed-basket preservation, free-throw
preservation, optional-refit failure, unknown totals and capture release. The
initial seven regressions reproduced three failures and five errors including
subtests before the source change. No real footage is required by the tests.

```sh
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -B -m unittest \
  ml.tools.test_arc_evidence_availability \
  ml.tools.test_point_geometry_integrity worker.test_shot_events -v
```

Private before/after inputs, reports, before-source snapshots and hashes remain
under the gitignored
`ml/data/experiments/calvin-trine-varied-approved-20270101/jumper-video-geometry/`
and `jumper-video-geometry-fixed-final/` directories. The adjacent
`evaluate_jumper_geometry.py` and `verify_jumper_geometry_fix_v2.py` preserve the
bounded replay protocol. After editing the live geometry source, the old
manifest's source hash is verified against its preserved before snapshot,
not falsely claimed to match the changed live file. No detector inference,
training, cloud spend, original-footage modification or deployment occurs.
