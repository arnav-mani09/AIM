# Unknown-point frontend integration audit

Local audit: December 10, 2026. Ownership is `aim-app/**` only. Existing edits
were retained and extended; no backend, worker, ML, migration, or gate files
were changed by this audit.

## Current contract and compatibility

Read `ml/docs/unknown_point_value_contract.md` together with the current
`backend/app/schemas/{shot_event,insights,season,worker_events}.py`, the point
provenance resolver, point reducer, and insights/season aggregation code. The
proposal is not a substitute for the current schemas. In particular:

- Kinds are `fg2`, `fg3`, `fg_unknown`, and `ft`. Read provenance is `model`,
  `manual`, `legacy_unresolved`, or null. Missing provenance on old film FG
  responses is conservatively unclassified on the frontend; FT remains separate.
  No confidence/status heuristic or coordinate-based guess establishes value.
- `pts` is the nullable exact recorded total; `pts_known` is a separate subtotal.
  `fg_unknown_a`/`fg_unknown_m` retain unknown attempts/outcomes. Both
  `point_coverage` and `fg_value_coverage`, plus their `*_games` maps, are consumed.
- `TeamInsights` already supplies `fg2m`/`fg2a`; these are retained, not computed
  as non-threes. Its zones include **both** `unknown` (missing spot) and
  `fg_unknown` (unclassified value). Unknown value must not acquire a court zone.
- Unknown makes make exact points, PPG and TS unavailable. Unknown misses alone
  do not invalidate points or eFG. Unknown attempts invalidate full-sample 3PT%
  and 3PA share. FG%, FT% and independent play cohorts remain intact.
- Pending/failed review results and no-ready aggregates cannot masquerade as
  ready-empty zero-point samples. Legacy aggregate responses without coverage
  lose unsupported exact points/classified splits; old insights scoring prose,
  dependent rates and zone allocation are hidden, not presented as known facts.
- Current raw schemas require new point fields. Frontend compatibility fields
  remain optional where an old response can omit them. An unavailable classified
  split is not fabricated as `0/0`; actual known zero classified counts remain
  valid subtotals.

## Consumer inventory and changes

| Consumer | Audit outcome |
| --- | --- |
| `lib/reviewApi.ts` | Canonical read guard, nullable display helpers, coverage/cohort labels, classified-only split helpers, and local box score preserve unknown outcomes without assigning two points. Fetch, create, patch, swap and rerun reads use the guard. |
| `lib/reviewMock.ts` | Drafts have model provenance; manual create and explicit kind patches return manual provenance. Unrelated edits and swaps retain existing provenance. |
| Film review page | New manual attempts start unclassified, not at an implicit two. All four choices remain optional. Score/split displays include visible coverage and unknown counts. Existing scope key, load-version checks, write lock, ready guard, keyboard exclusions and save-on-success behavior are preserved. |
| `components/FilmShotChart.tsx` | Located unknown shots remain clickable dots with a dashed ring and accessible kind label. All FG attempts, including missing spots, appear in the table. Unknown-value and classified-but-unlocated rows are separate. Finite coordinates only; no unknown-value court-zone inference. Header and row denominators are explicit. |
| `lib/seasonApi.ts`, `components/SeasonView.tsx` | Per-game and season nullable totals/subtotals, optional classified splits, per-game averages, unknown counters and value-coverage cohorts remain distinct. Season shot upload IDs and ready-game/play cohorts are preserved. |
| `lib/insightsApi.ts`, `components/InsightsPanel.tsx` | Current `fg_unknown` zone is recognized; location and value uncertainty stay separate. Full-FGA zone share denominator is labeled, including unknowns. Rates/prose are guarded for legacy/no-ready data. |
| `components/GameInsights.tsx` | Uses the same normalized insights and shared nullable tiles/zone table. Explicitly exposes unknown counts and value-coverage cohorts in compact mode. Scope-tagged results and abandoned-response cleanup are preserved and exercised offline. |
| `components/ScoutingView.tsx` | Already consumes `fetchInsights` and `TeamInsightsCard`; receives the corrected guard and presentation without changing selection, retry or scope behavior. |
| `components/PlaysPanel.tsx` | Only rebounds/turnovers; no point-kind arithmetic. Unavailable/partial play cohorts are independent. No assists/steals exposed. |
| `components/ChatPanel.tsx`, `lib/chatApi.ts` | Display backend chat text/citations; do not reduce point totals or fabricate shot kinds. Backend chat correctness remains a backend responsibility. |
| `lib/teamApi.ts`, `components/ShotChart.tsx`, game breakdown editor | Separate legacy `Possession.shot_value`/player-zone API, not film `ShotEvent`. Not widened to film kinds or used as film point evidence. See existing legacy issue below. |
| `lib/statsData.ts`, sample JSON, `/api/stats`, `/api/data`, marketing/sample views | Separate example/legacy data paths, not consumers of film shot-event point fields. No film totals are derived here. |

## Explicit PATCH semantics

The backend marks **any explicit `shot_type`** as manual, even if it equals the
stored kind. Therefore unrelated actions must not round-trip the whole event:

- Make/miss buttons send only `made`; team buttons send only `team`. `fix` adds
  only `status: "fixed"`, not the selected event's kind.
- Confirm, delete and restore send only `status`. Swaps do not resubmit shot kinds.
- Clicking a kind button, including the already selected kind, deliberately
  sends `shot_type`. Keyboard 2/3/F does likewise. Choosing unknown remains
  unknown even with manual provenance.
- The API serializes the caller's narrow patch unchanged. It trusts the returned
  canonical source, rather than manufacturing manual evidence on the client.

## Reproducible offline verification

Use the existing installed dependencies; no install, server, network, browser,
inference, real-film processing or backend write is required. From repo root:

```sh
node aim-app/scripts/check-unknown-points.cjs
aim-app/node_modules/.bin/tsc --noEmit --incremental false --project aim-app/tsconfig.json
cd aim-app
./node_modules/.bin/eslint \
  'app/dashboard/film/[uploadId]/review/page.tsx' \
  components/FilmShotChart.tsx components/GameInsights.tsx \
  components/InsightsPanel.tsx components/SeasonView.tsx \
  lib/insightsApi.ts lib/reviewApi.ts lib/reviewMock.ts lib/seasonApi.ts \
  scripts/check-unknown-points.cjs
git diff --check -- .
```

The standalone Node probe transpiles **actual working-tree TS/TSX** with the
installed TypeScript compiler. It does not copy the reducer or install a test
framework. Synthetic HTTP responses are injected into a VM-local `fetch`; there
is no live transport. Actual editor callbacks and PATCH serialization are
exercised. A minimal hook/effect runner exercises GameInsights loading, scope
changes and abandoned responses; JSX trees are inspected without a browser.
Review keyboard/write/scope guards additionally have source-structure checks;
those are not claims of DOM/keyboard end-to-end verification.

Results: **30 named offline checks pass**. TSC passes. Targeted lint passes with
the existing review-page `react-hooks/set-state-in-effect` warning at line 103.
Parent verification reproduced a plain targeted lint failure because the
`react-hooks` plugin was not registered in the flat configuration. The parent
fixed `eslint.config.mjs` to register the already installed plugin explicitly;
the ordinary command above now passes without an extra CLI plugin flag,
dependency changes or disabled rules.

Coverage includes mixed/all-unknown/unknown-miss/known/ready-empty/no-ready cases,
all provenance variants, deleted/restored unknowns, independent play availability,
actual unrelated/same-kind editor callbacks and narrow PATCH payloads, manual
mock provenance, nullable insights rates, legacy suppression, season shot scope,
located/unlocated unknown chart accounting, compact GameInsights coverage and
late-response rejection. The probe is deterministic frontend evidence, not a
backend cross-view/migration/release-gate test or model-accuracy claim.

## Remaining boundaries and issues

- Backend migration/release0018, worker artifacts and cross-view legacy/manual
  tests are owned elsewhere. This audit neither executes nor certifies that gate.
  A compatible backend is needed to persist explicit manual value evidence;
  old responses fail closed rather than inventing successful classification.
- The separate legacy possession editor is not a film `ShotEvent` consumer.
  A subsequent bounded fix removes its `shot_value ?? 2` edit default and
  omits the value on unrelated edits. See `POSSESSION_VALUE_RELIABILITY.md`
  and `scripts/check-possession-values.cjs`; no different API was redesigned.
- Legacy/sample stats fallback and backend-generated chat/scouting prose are not
  reimplemented here. Current compatible backend prose is trusted; unsupported
  old insights prose is hidden.
- No browser layout, real authentication, live API, migration, deployment or
  inference validation was performed. No coach review is required by these
  changes; hidden assists/steals remain hidden.
