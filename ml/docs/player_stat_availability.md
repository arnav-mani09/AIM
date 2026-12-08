# Offline player-stat point availability

## Demonstrated defects

Synthetic CPU-only tests reproduced these defects before changing
`ml/tools/player_stats.py`:

- `attribute` treated an absent `.threes.json`, an unmatched shot, an omitted
  `points`, or explicit `points: null` as a two-point FG. An unresolved make
  became exactly two points; an unresolved miss became a known two-point attempt.
- `box_score` presented known 3PT subtotals as exact totals even with unresolved
  FG values. It either crashed adding a null `pts`, or accepted an invented/stale
  numeric `pts` as an exact point total.
- The redundant `pts` field could disagree with `made`, `points_value`, or the
  FT kind. For example, a made three carrying stale `pts: 2` scored two.
- Unsupported FG values were accepted (and zero was replaced by two), unlike
  the corrected offline insights loader's validation.

The original nine-test reproduction ran under OS-level network denial and
reported 26 failing subtests and 11 errors. Log:
`/tmp/aim-player-stat-before.log`. These are accounting/availability defects,
not evidence about basketball detection or classification accuracy.

## Corrected semantics

Shot identity and point availability are independent. `player: null` and the
box-score `number: "unknown"` mean **unassigned identity**, not unknown points.
A confidently named player may still have an unresolved FG value. A shot with
unassigned identity can have a known two- or three-point value.

- FTs retain value one. FGs accept two, three, or null; missing FG values stay
  null, and unsupported nonnull values raise `ValueError` without coercion.
- Per-shot `points_value` remains null for unresolved FGs. A made unresolved FG
  has `pts: null`; every missed shot has `pts: 0` regardless of value availability.
- FGA/FGM/FTA/FTM still count recorded attempts and makes. `box_score` computes
  points from kind, value, and made status rather than trusting redundant `pts`.
- Any row with unresolved FGs adds `fga_value_unknown`, `fgm_value_unknown`,
  `pts_known`, `fg3a_known`, and `fg3m_known`. These are counts and known subtotals,
  not estimates or imputed values.
- `fg3a` is null when any FG attempt's value is unresolved. `fg3m` and `pts`
  are null only when at least one **made** FG's value is unresolved. Thus unknown
  misses alone preserve exact points and made-three counts. All unknown misses
  still yield exact zero points, not an unavailable zero.
- Nullability and numeric counts match `insights.player_report` across all 36
  ordered pairs of known-two/known-three/unknown and make/miss FG inputs.
  Fully-known `box_score` rows preserve their existing sparse Counter shape;
  consumers can use `row.get("pts_known", row["pts"])` for the known subtotal.
- CLI JSON writes null, not zero, for unavailable exact values. CLI text says
  `unavailable` and labels known subtotals rather than printing misleading totals.

## Callers and compatibility

Repository caller inspection found no backend/worker production caller of this
offline box-score function. `insights.load_game` reads the attribution file's
`shots` for identity/confidence but independently takes point values from
`.threes.json`; it does not consume this tool's box-score rows or per-shot `pts`.
`possession.py` imports identity helpers, not `box_score`. Those helpers and the
existing ambiguous-track-ownership `ValueError` remain unchanged. A new
regression verifies conflicting owners fail before shooter lookup.

Commands, filenames, player selection, confidence thresholds, jersey/team
mapping, and production schemas are unchanged. Offline consumers of newly
generated player-stat JSON must accept nullable points/3PT totals and the
additional fields on unresolved rows. Fully-known arithmetic is unchanged.
Previously generated files that already imputed a two cannot be diagnosed from
that number alone; regenerate from the original split/threes inputs if desired.
No data files were regenerated during this work.

## Validation

Run from the checkout root on macOS with network blocked:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools \
  ml/.venv/bin/python -m unittest \
  ml.tools.test_player_stat_availability \
  ml.tools.test_insight_point_availability \
  ml.tools.test_insights \
  ml.tools.test_point_geometry_integrity -v
```

Result: **71 tests pass**, including 14 new player-availability tests, 15 insight
availability tests, 11 existing insights tests, and 31 geometry tests. Log:
`/tmp/aim-player-stat-focused.log`. New tests additionally forbid socket creation,
connections, and address lookup, mock shooter lookup, reject video/crop access,
and use only constructed records and temporary JSON files.

The existing identity suite also ran: its nine ownership/conflict tests pass,
but two attribution tests still expect the former missing-value-as-two behavior.
Their fixture has no `.threes.json` yet asserts `points_value: 2` and `pts: 2`.
The combined initial post-fix run therefore had one failure and one error (the
latter includes Counter's inability to format null-valued counters in an
assertion diff). Log: `/tmp/aim-player-stat-after.log`. Those parent-owned tests
were not edited. To preserve their intended known-value identity control, the
parent can supply an explicit matching two-point threes record in that fixture;
alternatively update its expected unknown-value fields. The new suite separately
checks known-value controls and unknown-identity/unknown-value independence.

Parent integration supplied the explicit matching two-point record in the
identity fixture, preserving those tests as known-value attribution controls.
All **82 tests** in the combined availability, identity, insights and geometry
run now pass with OS-level network denial. An independent replay of all 14
new tests against `c02040f` reproduced **27 failing subtests and 13 errors**;
the updated tests pass without substituting missing values. That baseline
log is `/tmp/aim-player-stat-parent-before.log`.

A cache-only parent comparison against the same baseline preserved every
identity, attribution method, confidence, box and timestamp across all 120
Mitty and 142 Riordan records. Only unresolved point fields changed: six
attempts / three makes in Mitty, four attempts / one make in Riordan. Known
values remained identical. All ten per-game input checks retained their hashes;
the shared games config was checked twice. Summary:
`/tmp/aim-player-stat-parent-cache.json`. This is output-consistency evidence on
development caches, not a real-film accuracy evaluation or refreshed inference.

## Limits

This change does not infer missing physical locations or resolve identities,
reclassify shots, tune thresholds, or establish ground-truth correctness. It
cannot detect wrong nonnull point values or recover uncertainty erased in older
saved outputs. Availability covers recorded attempts, not full-game completeness.
No basketball accuracy improvement is claimed. No footage was opened/decoded,
no inference/training/network/install/live-data writes/commits/deployment or
subdelegation occurred.
