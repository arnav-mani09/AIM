# Recorded shot value availability

Implemented cross-stack contract, December 10, 2026. This replaces the production
fallback that represented unclassified field goals as definite two-pointers.
It improves data integrity, not recognition accuracy. No inference, training,
new-film evaluation or human adjudication was performed for this change.
Review remains optional; assists and steals remain hidden.

## Events and provenance

Shots accept `fg2`, `fg3`, `fg_unknown` and `ft`. `fg_unknown` is still a field
goal attempt and, when made, a field goal make. It is never assigned a numeric
value or discarded to make totals appear complete.

Revision `0018` adds nullable `shot_event.point_value_source`, without rewriting
legacy calls. New version-5 worker shots require `point_value_source: model`.
Non-shot events cannot assert value provenance; older worker payloads cannot
claim the new explicit source. Legacy integer versions and missing versions
remain readable, with value evidence resolved independently for each row.

`point_value_provenance.resolve_point_value` projects legacy evidence from the
immutable original call. Recognized legacy classifications are retained;
unsupported legacy two-point fallback calls become `fg_unknown` with source
`legacy_unresolved`. The current upload version, film-read flag, aggregate
confidence, and confirmed/fixed status do not prove a value was classified.
The original model call remains unchanged.

An explicit shot-type PATCH sets source `manual`, even choosing the same stored
value. A made/team/time/player/status-only patch does not. Manually added shots
also have source `manual`; choosing `fg_unknown` manually still leaves value
unresolved. Deletion excludes a row; restoration restores its value availability.
Team swaps do not promote value certainty. Existing reviewed-group preservation
and independent rebound/turnover coverage remain in place.

## Totals and rates

Film box scores, season, insights and chat use the same canonical shot projection.
The common fields are:

- `pts`: exact recorded-event total, null if any active made FG is unclassified.
- `pts_known`: numeric subtotal from classified makes and free throws, not an
  estimate of the missing values or a certified game score.
- `fg_unknown_a`, `fg_unknown_m`: unclassified FG attempts and makes.
- `fg2a/m`, `fg3a/m`: classified subtotals, not residual all-FG-minus-3PT counts.
- `point_coverage`: `complete` if exact recorded points are available; otherwise
  `partial` with a positive known subtotal, or `unavailable` with none.
- `fg_value_coverage`: `complete` if all observed FG values are classified;
  `partial` with classified and unclassified attempts, otherwise `unavailable`.

Coverage is value availability **within recorded events**, not full-game
detection completeness, adjudication, extraction recall or statistical accuracy.
An unknown miss alone preserves exact points (possibly zero). A successful
empty extraction produces genuine zeros; pending/failed film totals and a
season with no ready films have unavailable exact points instead.

FG% includes unknown FG outcomes. FT% remains independent. Exact PPG and TS%
are null when made FG values are unresolved. eFG% is null for unknown makes;
unknown misses alone do not alter its numerator. Full-sample 3PT% and 3PA share
are null with any unclassified FG attempt. Zone rows use `points`/`points_known`
and equivalent counters/coverage, with a separate unclassified-FG row.

Season sums additive classified/unknown counts, then recomputes availability;
it does not add nullable totals or convert null to zero. Season and insights
also expose per-game `point_coverage_games` and `fg_value_coverage_games` counts.
Chat receives the same counts and explicit instructions not to invent values.
No model subtotal or optional confirmation certifies an official score.

## Release and rollback gates

This source change does not apply a migration, deploy a Modal worker, refresh
existing caches, or establish live R2/PostgreSQL compatibility.

1. Use the normal reviewed database release procedure to apply the additive
   nullable `0018` column after `0017`; verify target database identity, physical
   schema, permissions and backups. Old backend writers tolerate the null column.
2. Release compatible backend and frontend readers before enabling version-5
   worker publication. Confirm all serving instances accept `fg_unknown` and
   nullable totals; avoid mixing old consumers with new events.
3. Verify `/ready` includes mapped shot columns. Its zero-row SELECT rejects a
   missing shot table or provenance column without reading film rows. It is not
   a full release certificate. The offline preflight requires the local `0018`
   declaration and checks a configured database revision only with explicit opt-in.
4. Deploy and verify the version-5 worker through the authorized release path.
   Do not infer worker/backend deployment parity from a git push.

`render.yaml` declares automatic backend deployment on push. A source push can
therefore trigger provider activity; it is not evidence the migration or other
release gates succeeded. Missing columns must fail readiness rather than admit
requests that cannot read shots.

Rollback is not simply downgrading the column: older readers reject
`fg_unknown`, and dropping provenance loses explicit same-value manual choices.
Stop new publishers, preserve/export new event kinds, explicit provenance and
originals, then coordinate compatible readers/data recovery before any rollback.
Never rewrite unknown baskets to `fg2` as a rollback shortcut. The migration's
mechanical downgrade is tested, but no safe live semantic rollback is claimed.

## Offline verification

From `backend`:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 .venv/bin/python \
  -m unittest discover -s tests -t . -q
```

`test_shot_events` covers every stat view, unknown makes/misses, optional manual
resolution, confirmation/team/outcome-only legacy edits, preserved originals,
deletion/restoration, swaps, empty versus unavailable extraction and transport
rejection before replacement. `test_season` covers mixed-game unknown cohorts.
`test_point_value_migration` exercises in-memory SQLite upgrade/downgrade and
offline PostgreSQL DDL, not live PostgreSQL concurrency. `test_readiness`
reproduced three failures before the shot-table readiness fix, including false
HTTP 200 with the new column missing. See frontend/worker integration documents
for their separate verification and limitations.

Final local run on December 10, 2026: **468 backend tests passed** with OS-level
network denial. Combined ML/worker discovery passed **579 tests**, with the
import-isolated rescan safety suite passing **7 more tests** separately. Frontend
actual-source harnesses passed **30 unknown-point checks** and **64 legacy-editor
checks**; TypeScript passed, and targeted ESLint reported no errors and four
existing effect warnings. These checks used synthetic/in-memory data and mocked
frontend requests, not a browser, live infrastructure, or new model inference.
