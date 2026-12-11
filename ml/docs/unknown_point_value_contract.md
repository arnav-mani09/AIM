# Unknown field-goal value: bounded integration audit and proposed contract

Implementation follow-up, December 10, 2026: the cross-stack implementation and
coordinated release requirements are documented in
`backend/docs/point-value-availability.md`. The audit below describes the
pre-integration state and original proposal; it is retained as historical
evidence, not a claim about currently deployed behavior.

## Scope and evidence

Local audit, 2026-12-02. **This is a proposal, not an implemented contract.** The
only owned file is this document. No existing source, tests, migrations, or other
documentation was edited. The parent's changes to `ml/tools/three_point.py`,
`ml/tools/test_point_geometry_integrity.py`, `ml/docs/point_geometry_integrity.md`,
and `ml/docs/classifier_capture_lifecycle.md` are outside this work's ownership.

Objective: stop presenting an unclassified FG as a classified two, without
requiring coach review, inventing the basket's value, discarding made baskets,
or claiming recognition/accuracy improvement. Attempts, outcomes, teams, FT/FG
separation, confidence thresholds, geometry, and group-retention policy are not
redesigned here. All proposed totals describe **recorded events**, not certified
full-game completeness or ground truth.

Inspection started with `backend/docs/play-coverage.md`,
`backend/docs/legacy-game-stats.md`, `ml/docs/stat_adapter_integrity.md`, and
`ml/docs/stat_reconciliation_audit.md`, then their implementation/tests. No model
inference, real film decoding, training, network, installs, live operations,
commits, pushes, or delegates were used. SQLite probes used `sqlite://` only;
test clients did not start the application's background poller.

## 1. Existing nullable-stat contracts to preserve

- `backend/app/services/shot_events.py::play_coverage` and
  `backend/app/schemas/shot_event.py::PlayCoverage`: rebound/turnover coverage is
  independently `complete`, `partial`, or `unavailable`. Unavailable counts are
  null; observed partial counts are labeled; successful empty extraction is zero.
  Deletion tombstones preserve observed category coverage. These states describe
  extraction, not accuracy. Do not reuse them as point-value evidence.
- `backend/app/api/v1/routes/season.py::read_season` and
  `backend/app/api/v1/routes/insights.py::_covered_insights`: category-specific
  cohorts and denominators prevent unavailable games becoming zero or unrelated
  categories establishing coverage. Carry this discipline into point totals,
  without changing play cohorts.
- `backend/app/services/stats.py::StatsService.get_stats` and
  `backend/tests/test_legacy_stats.py::LegacyStatsTest`: legacy confirmed,
  player-attributed `Possession.shot_value` is a **different data model** from film
  `ShotEvent.shot_type`. Its eFG is null for unsupported/unknown recorded values;
  offensive rating/turnover rate remain null without possession evidence. Tests
  include `test_unknown_point_value_prevents_partial_efg`,
  `test_observed_all_misses_is_zero_not_unknown`, and
  `test_empty_game_has_no_invented_rates_or_possession_share`.
- Existing film `TeamLine.pts`, insights `TeamInsights.pts` / `ZoneRow.points`,
  and corresponding TypeScript fields are **nonnullable**, unlike play counts.
  Nullable percentages already exist; point availability does not. No current
  review status certifies that a shot's numeric value was specifically reviewed.

## 2. Actual end-to-end path and correction paths

| Boundary | Exact files/functions and fields | Current behavior / integration consequence |
| --- | --- | --- |
| Classification | `ml/tools/three_point.py::classify`, `_classify`, `no_takeoff_points`; split-shot `points`, `margin`, `arc_source`, `take`, `court_x`, `court_y`, `zone` | `points=None` can survive classification. A no-takeoff heuristic can also return an actual 2/3 call; missing takeoff or missing margin alone does not establish unknown. Parent owns geometry/capture changes. |
| Worker adapter | `worker/shot_events.py::build_events`, `shot_type_confidence`, `_validate_events`, `box_score`; `EVENTS_VERSION=4` | FG uses `fg3` iff `points==3`, otherwise `fg2`. No film/failed classifier has `parts.shot_type=0.3`; a completed run with no value normally gets `0.5`. A real call with no margin gets `0.6`. Aggregate confidence is not a value-availability flag. `detail` stores geometry/provenance but **not `points`**. `three_point` is an upload-level diagnostic string. |
| Transport/artifact | `worker/film_worker.py::_make_events` | Downloads tracks/optional film, calls adapter, writes `<tracks stem>.events.json` to R2, returns events plus `events_key`, `film_key`, timings. Film download failure still publishes shots with no film. This audit never invoked this function. Stored artifact `box_score` is not the backend's authoritative total. |
| Collector validation | `backend/app/services/film_processing.py::refresh_events`; `backend/app/schemas/worker_events.py::WorkerEvent`, `WorkerEventsPayload`, `WorkerEventsResult` | Checks source artifact, film ownership, times, team, kind/outcome. Shot kinds accept only `fg2`, `fg3`, `ft`; `none` is for plays. Neither null nor `fg_unknown` is currently valid. Validation failure keeps prior rows and marks extraction error. Validated objects are used for checking; the original result dict is passed to persistence, so ignored extra metadata currently survives that path. Do not rely accidentally on that implementation detail for a new contract. |
| Persistence | `backend/app/services/shot_events.py::_row`, `load_events`; `backend/app/models/shot_event.py`; `backend/app/models/game_upload.py` | `shot_event.shot_type` is a nonnull SQL string. `_row` uses `e.get('shot_type') or 'none'`, not a nullable FG representation. Immutable `original` includes the raw call, `parts`, `detail`, version. `GameUpload.events_info` stores version/window/`three_point`/possession/play coverage, not an authoritative per-row value flag. |
| Reruns | `load_events`; film route `rerun_shot_events` | Draft-only shots are replaced independently of plays; **any nondraft shot freezes the whole shot group**. A team-only correction or swap can retain fallback siblings indefinitely. Retained originals retain their own version, even when upload metadata comes from a newer result. Never interpret historical rows using only current `events_info.version` or `three_point`. |
| Film read | `backend/app/api/v1/routes/film.py::_events_response`; `ShotEventRead`, `ShotEventsRead`, `TeamLine` | Sends shot rows (including deletion status), visible plays, coverage, and recomputed `shot_events.box_score`. Backend FG membership is explicitly `fg2/fg3`; points = `2*FGM + 3PM + FTM`. No confidence/review gating. |
| Insights | `backend/app/api/v1/routes/insights.py::read_insights`, `_covered_insights`; `backend/app/services/insights.py::count_shots`, `team_report`, `scouting_lines` | Reads persisted ready-film rows through `ShotEventRead`, skips deleted shots. Every non-FT input is currently treated as either fg3 or fg2. Points feed PPG, TS, zone points, and scouting prose; FG split feeds eFG/3PA rates. Zone classification follows current value and coordinates, not just stored zone text. |
| Season | `backend/app/api/v1/routes/season.py::read_season`; `backend/app/schemas/season.py` | All ready uploads contribute counts; `LINE_KEYS` includes `pts` and is summed with integer `+=`. Per-film box scores, season totals, and flattened `SeasonShot` all need compatible semantics. Ready means extraction done, not coach reviewed. |
| Chat | `backend/app/services/chat.py::_live_events`, `_line`, `_box`, `run_tool`, system instructions / tool definitions | `list_games` computes score via backend box score. `get_box_score` and `compare_games` use separate `_line` integer math, including player-number subgroups. `list_shots` returns kind/outcome but no value availability. Chat needs structured metadata **and** instructions against describing a known subtotal as a final score; tests use fake clients, not live chat. |
| Frontend aggregation | `aim-app/lib/reviewApi.ts::ShotType`, `ShotEvent`, `TeamLine`, `boxScore`; review page `app/dashboard/film/[uploadId]/review/page.tsx` | Review recomputes local totals with `useMemo(boxScore(...))`. Every non-FT/non-fg3 made shot becomes two. Backend-only changes cannot fix local totals. `lib/reviewMock.ts` also needs contract parity. |
| Frontend displays | `aim-app/components/SeasonView.tsx`, `InsightsPanel.tsx`, `GameInsights.tsx`, `FilmShotChart.tsx`; `lib/seasonApi.ts`, `lib/insightsApi.ts`, `lib/shotZones.ts` | Season divides `pts` by games, prints game scores and totals. Insights prints/interpolates `pts`, zone points, PPG and nullable rates. Film chart includes every non-FT, but labels non-fg3 as 2 and assigns a two-point zone. Unknown spot and unknown value must not be conflated. |
| Manual changes | film routes `update_shot_event`, `add_shot_event`, `swap_shot_event_teams`; service `apply_patch`, `swap_teams`; `ShotEventPatch`, `ShotEventCreate` | Explicit 2/3/FT patches exist; null kind is rejected. Any changed call field sets `fixed`, status-only confirmation does not change value, delete wins, and `original` stays unchanged. Added shots are `fixed`, confidence 1, `original=None`. Team swap sets drafts fixed without verifying 2/3. |
| Review UX | review page `update`, `fix`, `SHOT_LABEL`, shot choices, keyboard handlers | Saves returned event into local state. Keys 2/3/f change kind; confirm is separate; adding a shot currently defaults to fg2. Unknown display and optional correction must work without a forced queue, blocking gate, or request to review every unknown. |

`backend/app/services/clip_stats.py` and legacy shot-chart/possession APIs consume
`Possession`, not this film-event chain. Do not migrate their nullable shot values
or confirmation workflow as part of this change. `ml/tools/insights.py` is a
separate offline split/threes consumer, not the production insights service;
its `load_game` already sets `value_known` and `count_shots` increments
`fga_value_unknown`, but `value = points or 2` still supplies numeric points.
Those diagnostics are not an end-to-end nullable-total contract. Its reports
require a separately scoped parity follow-up if their outputs are to be
compared. No offline analysis was run on real stored data.

## 3. Known behavior versus newly reproduced integration hazards

### Already known / existing behavior, not a new accuracy finding

1. Unknown 2/3 becomes fg2 and scores two. The existing
   `worker/test_shot_events.py::ShotClassificationFailureTest` already asserts
   fallback fg2 and a three-point team total for one fallback FG make plus an FT
   make. Synthetic completed-but-unclassified classification reproduced the same
   total with `parts.shot_type=0.5`; synthetic failure reproduced it with `0.3`.
2. A synthetic version-4 fallback persisted `shot_type='fg2'`, original
   `parts.shot_type=0.5`, and upload diagnostic `ran: 1 of 1 ... without a takeoff`.
   A team-only patch made it `fixed`; a later fg3 rerun retained that fg2 and team
   correction. This is the existing intentional group-retention policy, not a
   new reconciliation bug.
3. Current validators reject both a null kind and `fg_unknown`. Simply emitting
   either from the worker is not a compatible fix and will fail processing.

### New synthetic reproductions: latent bugs if unknown is introduced alone

With a single made FG represented as `fg_unknown` (and separately null), direct
calls deliberately **bypassed today's rejecting schema**:

| Actual helper exercised | Observed FGM/FGA | Observed points |
| --- | --- | --- |
| Backend `shot_events.box_score` | 0/0 | 0: basket silently omitted |
| Backend chat `_line` | 0/0 | 0: basket silently omitted |
| Backend insights `count_shots` | 1/1; also increments fg2 | 2: uncertainty becomes a two |
| Actual frontend `reviewApi.ts::boxScore`, transpiled locally in a Node VM | 1/1 | 2: uncertainty becomes a two |

These are reproduced **integration hazards on out-of-contract input**, not a
claim that current validated production traffic already carries unknown enums.
They establish why widening the worker enum alone, adding an early `continue`,
or using JS's existing non-three branch is unsafe. No additional reachable
production defect or accuracy gain was established by this audit.

## 4. Smallest safe contract recommended

Use **`shot_type='fg_unknown'`** for an identified FG whose 2/3 value is not
available. Keep `made`, team, timestamp, ID, and all provenance. Do not use null
kind (ambiguous with missing/malformed data), `none` (play sentinel), `ft`, a
numeric zero value, confidence thresholds, or a nominal fg2 plus a hidden caveat.
`fg2` means an actual 2-point classification or an explicit manual 2 selection;
it does not mean model accuracy or coach certification.

Proposed additions:

- Worker event and public shot enum: `fg2 | fg3 | fg_unknown | ft`. Model `points`
  2/3 yields those classified kinds; `points=None` yields unknown. Preserve the
  existing distinction between a legitimate no-takeoff heuristic call and no
  call. Invalid types/nonfinite or unsupported numeric values remain errors,
  not invented unknown successes. Keep existing confidence semantics separate.
- One nullable persisted `ShotEvent.point_value_source` string, also exposed on
  public shots: `model | manual | legacy_unresolved`, with null meaning **legacy
  provenance needs resolution**, not known. New worker kinds set `model`;
  explicit manual value selection/addition sets `manual`. `legacy_unresolved`
  always projects to fg_unknown. This is the only proposed new DB column.
  Unknown with source model remains unknown; source is not a confidence score.
- Public team/zone point summaries: nullable `pts` (zone spelling `points`),
  additive `pts_known: int`, `point_coverage: complete | partial | unavailable`,
  `fg_unknown_a: int`, `fg_unknown_m: int`, and
  `fg_value_coverage: complete | partial | unavailable`. Zone summaries need the
  equivalent fields if they can contain unresolved made FG. Avoid nullable
  counts of observed attempts/makes; unknown baskets remain explicitly counted.

The provenance column is justified by same-value historical corrections: a
legacy stored fallback fg2, a team-only fix, and an explicit human selection of
fg2 otherwise look identical. Neither `fixed`, `confirmed`, `updated_by_id`, nor
upload-level flags solve this. Mutating `original` to encode edits would violate
its immutable training/provenance purpose. A mutable per-event override JSON map
on the upload is not smaller or safer than one per-row column.

### Point arithmetic and availability

For undeleted recorded shots, per team/cohort:

```text
FGA = fg2a + fg3a + fg_unknown_a
FGM = fg2m + fg3m + fg_unknown_m
pts_known = 2*fg2m + 3*fg3m + ftm
pts = pts_known if fg_unknown_m == 0 else null
```

`fg2*`/`fg3*` count only classified attempts/makes, never residual
`FGA - 3PA`. `point_coverage` is complete if no unresolved made FG remains,
partial if both unresolved makes and known made scoring events exist, and
unavailable if unresolved makes exist but no made scoring event has a known
value. `pts_known=0` in that last case is a **known contribution**, not a final
score. `fg_value_coverage` instead concerns all FG attempts: complete with no
unknown FG attempts, partial with both known/unknown FG attempts, unavailable
when all FG attempts are unknown. These are value-availability states, not
claims of full-film detection coverage.

| Recorded ready-film sample | `pts_known` | `pts` | Point coverage | FG-value coverage |
| --- | --- | --- | --- | --- |
| Successful empty event extraction | 0 | 0 | complete | complete (vacuous) |
| One unknown FG miss | 0 | 0 | complete | unavailable |
| One unknown FG make | 0 | null | unavailable | unavailable |
| Known FT make + unknown FG make | 1 | null | partial | unavailable |
| Known FG2 make + unknown FG miss | 2 | 2 | complete | partial |
| Known FG3 make + unknown FG make | 3 | null | partial | partial |

Pending/failed extraction is not a successful empty sample: show unavailable
points using existing extraction status; exclude it from ready-film aggregates.
No-ready-film season totals should be unavailable, not a fabricated 0-point
season; distinguish that from a ready empty film. A deleted unknown basket is
not counted; restoring it restores its unresolved state. No inferred 2/3 or
minimum/maximum score is required by this contract.

### Derived statistics, cohorts, and presentation

- FG% and FT% remain computable from observed outcomes, including unknown FG.
  FGA-based possession denominators remain valid under the existing play-cohort
  rules; unknown value must not remove FGA or change rebound/turnover availability.
- Exact PPG and TS are null when their cohort's `pts` is null. eFG requires known
  3PM, so unresolved **made** FG makes it null; unknown misses alone do not alter
  its numerator. 3PA share and full-sample 3PT% require classified FG attempts;
  return null when unknown FG attempts could change their numerator/denominator.
  Known split counts may still be shown explicitly as classified-only counts,
  never as complete 2PT/3PT totals. Preserve existing zero-denominator nulls.
- Sum `pts_known` and unresolved counts over **all selected ready films**. Never
  sum nullable `pts`, coalesce it to zero, average only classified games under an
  all-games label, or average per-game percentages. Recompute aggregate
  availability from summed counts. Add per-team complete/partial/unavailable game
  counts for both value coverages where season/insights reports use cohorts.
- Unknown-value shots remain in attempts/makes and any located shot dots.
  Do not assign a two- or three-dependent zone from an unknown kind. Keep
  coordinates/provenance, expose unclassified attempts/makes, and distinguish
  unknown value from unavailable court location. Zone percentages must state
  their denominator; unknowns must remain accounted for, not vanish from shares.
- UI: `FG (2/3 unclassified)`, `Points unavailable: N made FG unclassified`, or
  `X known points + N made FG unclassified`. No numeric final score, winner,
  margin, rank, advantage, or definitive scoring prose from a partial subtotal.
  Known complete totals can display normally with value-coverage context.
  Never render null as 0, literal `null`, `NaN`, or an unexplained blank.
- Chat tool results must include availability/counts for game and player totals,
  game lists/comparisons, and shot details. Instructions must prohibit replacing
  missing values with two or interpreting coach-review counts as value evidence.
  Apply the same null rules to generated scouting lines and zone narratives.

### Optional correction semantics (no review requirement)

An explicit value patch to fg2/fg3/ft records `point_value_source='manual'`,
**even if the raw legacy `shot_type` string is unchanged**. Explicit fg_unknown
clears value certainty and remains unknown. Omitted kind, confirm-only, team,
time, make/miss, player-number edits, and team swaps do not establish value.
Switching make/miss changes the unresolved-made counter without inventing value.
Deletion/restoration preserve source and original. Manual creation must ask for
an explicit selected value or allow unknown; do not silently use the current
new-shot fg2 default as evidence. Existing optional 2/3/FT controls remain useful;
do not add a required review queue, extra approval, or block ready status.

Reruns must keep corrected/retained shot groups and their per-row sources exactly
as before. A new worker payload must not upgrade retained legacy uncertainty.
New draft groups get the new contract; plays remain independently replaceable.

## 5. Historical data, migration, and rollout

**Do not blindly bless or rewrite every stored fg2 as a classified two.** Conversely,
do not erase genuine manual values or turn every legitimate model call unknown.
Proposed read-time canonical resolver, shared by API serialization and every
aggregator, precedes any optional backfill:

1. Explicit new-contract source/kind wins after consistency validation. Manual
   known values stay known. Unknown kind never scores two.
2. For legacy source-null rows, preserve manual additions (`original=None` with
   the existing manual-shot shape), and a current kind different from immutable
   original kind as an explicit value change under the inspected write paths.
   Keep FT and existing classified fg3 calls; these are stored calls, not newly
   verified truth. Malformed/inconsistent records must not be silently trusted.
3. For original fg2 still stored as fg2, resolve only with documented per-row
   evidence and recognized producer semantics. The observed `parts.shot_type`
   0.3/0.5 fallback signatures are useful negative evidence, **not a general
   confidence cutoff**. Missing diagnostics, unsupported old versions, or
   ambiguous same-value manual edits remain `legacy_unresolved` and project to
   fg_unknown. Positive supported-call provenance can preserve a classification;
   do not require margin/coordinates when a legitimate heuristic lacks them.
4. Historical `fixed`/`confirmed` alone cannot prove a value was chosen. Some
   historical same-value choices cannot be recovered from available fields.
   Conservatively showing unknown is deliberate lost-provenance handling, not
   an assertion that the human was wrong or an invitation to mandatory review.

Before implementing positive legacy recognition, enumerate actual supported
producer formats from repository history/fixtures. This audit did **not** census
production rows/artifacts or establish that every version-4 artifact has identical
semantics. No inference from upload metadata to an individual retained row.

`0015_shot_events.py` creates plain SQL string `shot_type` and JSON `original`;
fg_unknown itself needs no SQL enum or nullability migration. Add a new Alembic
revision for nullable `point_value_source` (no default that certifies old rows).
The resolver can safely project historical uncertainty without modifying
`original`, IDs, teams, outcomes, statuses, timestamps, deletion tombstones, or
reviewed groups. An optional later idempotent backfill materializes only resolved
classification/source decisions, with a dry-run unresolved count and rollback
plan; it must not decode film, rerun inference, require review, or overwrite
human data. Existing R2 event artifacts remain immutable historical inputs;
re-importing old payloads must use the same compatibility resolver.

Rollout is **not wire-compatible with unmodified consumers**: the enum widens
and `pts` becomes nullable. Do not call additive metadata alone a safe rollout.

1. Migrate the nullable source column; deploy backend resolver, validators,
   all aggregators, schemas, chat rules, and tests with unknown emission disabled.
2. Deploy frontend types, local arithmetic, labels, mocks and nullable displays;
   handle missing new-server metadata as legacy-unavailable, never certified
   complete. Old client sessions still default unknown to two: retire/reload
   them or use a negotiated/versioned API. An old server cannot provide truthful
   per-shot certainty from its current response; require upgrade rather than
   pretending to recover certainty client-side.
3. Only once compatible readers are active, enable a version-bumped worker
   contract (proposed events version 5). Explicitly validate version-5 source and
   kind consistency while retaining support for recognized legacy payloads.
   Verify that polling validation and loader normalization agree and are atomic.
4. Rollback must disable new emission without restoring old readers over stored
   unknowns. Keep the compatible reader/resolver/schema while unknown rows exist.
   Do not downgrade unknowns to fg2 for compatibility. No deployment performed.

## 6. Disjoint implementation slices for future agents

These are ownership boundaries, not delegated work. Agree on the fields/formulas
above first; do not let each slice invent a different availability definition.

| Slice | Exclusive file ownership | Required concrete work / handoff |
| --- | --- | --- |
| A: worker adapter | `worker/shot_events.py`, `worker/test_shot_events.py` | Emit unknown without losing outcomes; widen adapter validator; update cached box score; bump events version; synthetic no-film / no-call / failed-classifier / known-control tests. Preserve all parent's geometry/capture work; no edits to `three_point.py` or point geometry tests/docs. Hand off version-5 fixtures. |
| B: persistence, canonical reducer, public contract | `backend/app/models/shot_event.py`, new Alembic revision, `backend/app/services/shot_events.py`, `backend/app/schemas/worker_events.py`, `backend/app/schemas/shot_event.py`, new `backend/tests/test_unknown_point_values.py` | Own shared resolver/reducer, provenance persistence, legacy payload normalization, explicit same-value patch detection, schema fields/defaults and atomic rejection. Test immutable originals, legacy ambiguity, swaps, deletes/restores, retained groups. Export resolver/reducer for other slices; do not modify their route/test files. |
| C: film/collector integration | `backend/app/api/v1/routes/film.py`, `backend/app/services/film_processing.py`, `backend/tests/test_shot_events.py`, `backend/tests/test_worker_event_results.py` | Consume B's canonical read contract; set provenance on manual create; preserve processing/source/time validation and response behavior. Test known/unknown transport, raw legacy imports, 422 for malformed values, no-op manual fg2 selection, cross-upload auth and full film response. Existing exact-key assertions need intentional updates. |
| D: insights and season | `backend/app/services/insights.py`, `backend/app/api/v1/routes/insights.py`, `backend/app/api/v1/routes/season.py`, `backend/app/schemas/insights.py`, `backend/app/schemas/season.py`, `backend/tests/test_insights.py`, `backend/tests/test_season.py` | Use B's canonical kinds and point reducer; correct rates, zone accounting, prose, summed counts and ready-film cohorts. Test mixed films/teams, unknown miss versus make, all-unknown, no-ready versus ready-empty, unaffected play cohorts. |
| E: chat | `backend/app/services/chat.py`, `backend/tests/test_chat.py` | Remove independent scoring assumptions via shared reducer; cover lists, boxes, comparisons, player groups, list_shots metadata and instructions. Fake LLM only; verify no authoritative-score prose with null totals. |
| F: frontend contract and views | `aim-app/lib/reviewApi.ts`, `lib/reviewMock.ts`, `lib/seasonApi.ts`, `lib/insightsApi.ts`, review page, `components/SeasonView.tsx`, `components/InsightsPanel.tsx`, `components/GameInsights.tsx`, `components/FilmShotChart.tsx`, `lib/shotZones.ts` (all under `aim-app`) | Mirror reducer truth table in local arithmetic; explicit value controls/source update responses; unknown labels/dots, known-subtotal/nullable total displays, old-server guard. Existing package has no test script/harness: use isolated existing TypeScript transpilation probes, configured lint/type checks; do not introduce a test framework in this bounded slice. Read `aim-app/AGENTS.md` before editing. |

Sequence: A can prepare fixtures, B defines the shared contract, C/D/E integrate
against it, F mirrors it; activation waits for all slices. Parent remains sole
owner of geometry/lifecycle files. Offline `ml/tools/insights.py` parity, if
required, should be a separate owner/slice, not overlapping these agents.

## 7. Validation performed and acceptance matrix

Existing coverage exercised, without modifying tests:

- **28 worker tests pass**: `worker.test_shot_events`, including
  `ShotTypeConfidenceTest`, `BoxScoreTest`, `ExtractionCoverageTest`,
  `AdapterIntegrityTest`, `TracksAndSplitContractTest`,
  `ShotClassificationFailureTest`, `CourtSpotTest`. CPU synthetic helpers/frames only; a global
  `cv2.VideoCapture` guard forbade real capture during this run.
- **99 backend tests pass** across `tests.test_shot_events`,
  `tests.test_worker_event_results`, `tests.test_insights`, `tests.test_season`,
  `tests.test_chat`, `tests.test_legacy_stats`. Key existing regressions:
  `test_automatic_shot_corrections_refresh_all_views_with_reviewed_plays`,
  `test_rerun_keeps_reviewed_shots`, `test_shot_changes_do_not_rewrite_independent_rebound_evidence`,
  `test_independent_category_totals_and_cohort_counts`,
  `test_successful_empty_result_remains_a_valid_zero`,
  `test_invalid_calls_cannot_be_published_as_ready`, and the nullable legacy
  tests in section 1. These verify existing behavior, not the proposed contract.
- Additional in-memory probes reproduced sections 3's persisted fallback,
  team-only fixed retention, rejecting worker/read schemas, and divergent
  aggregators. The frontend probe transpiled the actual `reviewApi.ts` through
  the already-installed local TypeScript package in a Node VM, stubbed imports,
  and forbade fetch. It did not execute a browser or install dependencies.

Test invocations used `PYTHONDONTWRITEBYTECODE=1` and patched
`socket.socket.connect` / `socket.create_connection` to raise on any network
attempt. Backend ran in `backend/` with its existing `.venv/bin/python`;
worker ran from repo root with `ml/.venv/bin/python`. Reproduction outline:

```python
import socket, unittest
from unittest.mock import patch

def blocked(*args, **kwargs):
    raise AssertionError("network prohibited by audit")

with patch.object(socket.socket, "connect", blocked), patch.object(socket, "create_connection", blocked):
    suite = unittest.defaultTestLoader.loadTestsFromNames([
        "tests.test_shot_events", "tests.test_worker_event_results",
        "tests.test_insights", "tests.test_season", "tests.test_chat",
        "tests.test_legacy_stats",
    ])
    result = unittest.TextTestRunner().run(suite)
    assert result.wasSuccessful()
```

Future release acceptance must exercise every point truth-table row in worker,
backend reducer, film API, insights, season, chat including player subgroups, and
frontend reducer. Add historical fixtures for missing `original`, absent parts,
recognized fallback signatures, legitimate missing-margin calls, ambiguous
fixed/confirmed rows, explicit same-value manual selection, original/current
kind differences, retained-group mixed versions, repeated reruns, team swaps,
delete/restore, and re-imported old artifacts. Verify per-team independence,
mixed known/unknown films, empty/failed states, no nullable arithmetic coercion,
and unknown baskets retained in FGM/FGA. Keep invalid payload rejection atomic.

No new production code or tests are delivered here. No production inventory,
migration/backfill, live deployment, browser visual verification, scorebug truth
comparison, performance measurement, or model-accuracy gain is claimed.
