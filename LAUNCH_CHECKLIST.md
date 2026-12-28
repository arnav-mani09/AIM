# Coach pilot launch gates

This checklist separates code-level evidence from live verification. A source
push, passing tests, or healthy web process does not certify a usable film pipeline
or accurate basketball statistics. Review remains optional for coaches.

## Latest local verification

- December 28 bounded experiment: a two-epoch L4 smoke completed on existing
  labeled images, with isolated snapshot, fixed resources and no GPU fallback.
  Original annotations are preserved. 65 focused training controls and all 919
  ML/worker tests pass offline. Detector AP 0.611514 on 44 reused development
  frames is not box-score accuracy or an independent improvement result. No
  production-model promotion. See `ml/docs/budget_training_smoke_20261228.md`.
- Six proposed online game/statistics pairs are split into training, development
  and reserved tests. File access, permission and complete usable coverage are
  still gates. See `ml/docs/online_game_shortlist_20261228.md`.
- December 28 event-time follow-up: worker adapters retain supplied observation
  times and validate original window bounds. Distinct identities no longer
  merge through centisecond rounding; exact duplicates still reject. All 900
  ML/worker tests and a synthetic two-runtime backend-ingestion probe pass.
  Source PTS/alignment and basketball accuracy remain unverified. See
  `ml/docs/event_time_integrity.md`.
- December 28 upload recovery follow-up: storage 403 can refresh that part's
  signed URL within the existing retry bound. Cancellation prevents late PUTs;
  failed renewal/control POSTs are not automatically replayed. All 32 upload
  checks, full frontend reliability, TypeScript and targeted lint pass offline.
  Live R2/browser acceptance remains outstanding. See
  `aim-app/UPLOAD_CONTROL_RELIABILITY.md`.
- December 28 offline color follow-up: malformed/non-finite references reject
  before capture acquisition, and exact equal-distance evidence abstains instead
  of favoring group 1. The uncertainty ratio is unchanged; synthetic controls
  preserve valid crop/clock/cleanup behavior. See `ml/docs/player_color_integrity.md`.
- December 28 offline attribution follow-up: timestamp-zero gather evidence is
  preserved in candidate windows and color-box lookup. Positive/missing gather
  and free-throw timing retain existing behavior. Synthetic tests reproduce
  wrong-player/wrong-box selection before the fix; see
  `ml/docs/player_gather_time.md`. No production jersey-attribution claim.
- December 28 publication follow-up: backend validation now rejects duplicate
  worker event identities before replacing drafts. Prior results survive invalid
  completed jobs; distinct coincident types/teams remain supported. All 97
  focused tests pass offline. The full checkpoint also passes: 741 backend tests,
  frontend reliability, TypeScript and 883 ML/worker tests. See
  `backend/docs/worker-event-uniqueness.md`.
- December 28 evaluation follow-up: comparison three-point totals are scoped to
  exact game blocks. Missing team totals and game-ID prefixes cannot silently
  borrow another matchup's data. Synthetic controls cover both rejections and
  valid counts; see `ml/docs/three_point_evaluation_coverage.md`.
- December 26 made-event evaluation follow-up: unresolved made field goals no
  longer become two points in scoreboard-comparison totals. Exact scoring is
  nullable with known subtotals and unknown counts; event precision/recall is
  unchanged. Synthetic CLI/JSON controls cover the reporting paths. See
  `ml/docs/three_point_evaluation_coverage.md`.
- December 26 evaluation follow-up: unresolved two/three-point predictions no
  longer earn correct-two credit. Reports distinguish all-label correctness,
  resolved-only accuracy and prediction coverage. All 873 ML/worker tests pass
  offline; no new real-game accuracy claim. Historical scores need re-evaluation.
  See `ml/docs/three_point_evaluation_coverage.md`.
- December 26 clip-correction follow-up: explicit rejections no longer count in
  clip context; reconfirmed events return on refresh. Pending rows stay available
  with Unreviewed labels, and UI counts are recorded events, not ball touches.
  The full offline checkpoint passes: 736 backend tests, frontend reliability,
  TypeScript and 866 ML/worker tests. The network-denied production build passes
  with mocked fonts and no dotenv loading; browser/live acceptance is outstanding.
  No migration or automatic film-scoring change; see `backend/docs/clip-association.md`.
- December 26 model-color follow-up: off-screen floor patches no longer borrow
  the last image row and suppress jersey-color votes. Valid torso and visible
  floor evidence remain intact; thresholds are unchanged. All 47 focused checks
  and 866 ML/worker tests pass offline. The two-game cached census found no
  instances of this specific defect, so no game-accuracy gain is claimed. See
  `ml/docs/holder_floor_visibility.md`.
- December 26 clip-context follow-up: current authorized overlaps are read on
  refresh, so events logged/retimed after publication and late source-game links
  no longer leave clip context empty. GET requests make no database writes;
  historical link rows stay unchanged. All 93 focused tests and 734 backend tests
  pass offline. No migration or live performance claim; see
  `backend/docs/clip-association.md`.
- December 26 raw-result follow-up: full worker dictionaries must be serializable
  to finite JSON before event replacement. Unsupported metadata/evidence and
  cyclic containers now produce a recoverable error instead of repeatedly
  failing persistence. Prior results are preserved; all 111 focused tests and
  the final 731-test backend suite pass offline. Frontend/model code is unchanged
  from the prior passing checkpoint. See `backend/docs/worker-json-publication.md`.
- December 26 publication follow-up: same-name roster players remain separate
  in recorded-event insights. Out-of-storage-range worker/manual player numbers
  are rejected before writes; invalid completed jobs become recoverable errors
  without replacing previous results. All 727 backend tests, frontend reliability,
  TypeScript and 862 ML/worker tests pass offline. The interrupted pipeline check
  was rerun separately. No migration or live accuracy claim; see
  `backend/docs/stat-identity-boundaries.md`.
- December 26 correction follow-up: removing a player from a non-shot manual
  event preserves authorized team scope instead of rejecting the correction or
  hiding the event. Shots still require a shooter; all 33 focused ownership and
  game-boundary tests and the final 719-test backend integration run pass. This
  is separate from automatic film attribution.
- December 26 deployment-request follow-up: Render hook requests are HTTPS-only,
  bounded, 2xx-only and never automatically replayed. Timeout/failure output is
  sanitized; all 12 fake-HTTP hook/readiness tests pass. This is not evidence that
  a deployment was delivered or that the live database is ready.
- December 26 ownership integration: the complete offline checkpoint passes
  all four checks, with a final 713-test backend rerun after the SQLite fix;
  frontend reliability, TypeScript and 862 ML/worker tests pass. The production
  frontend build and offline PostgreSQL `0015 -> 0023` SQL rendering also pass.
  Independent review found and fixed unsafe SQLite batch recreation with
  incoming clip/replay references. Migration `0023` remains unapplied live. See
  `PROGRESS_REPORT_2026-12-26.md` for current evidence and prioritized live gates.
- December 24 manual-ownership follow-up: new manual/CSV possessions retain the
  authorized team explicitly, fixing invisible playerless non-shot events.
  Legacy unattributed rows are not guessed; contradictory owner/player data is
  excluded from team queries. CRUD, counts, charts, clips, replay/tombstone and
  authorization regressions pass in 127 focused checks. Authored revision `0023`
  is required by readiness/preflight but has not been applied live; see
  `backend/docs/manual-possession-ownership.md`.
- December 24 complete local checkpoint: `python3 tools/check_coach_demo.py`
  passes all four checks on the completed reliability milestones: 696 backend
  tests, frontend reliability, TypeScript and 862 ML/worker tests. The production
  frontend build also passes with network access denied. Offline PostgreSQL SQL
  for `0015 -> 0022` renders successfully without private dotenv loading or a
  database connection; no SQL was applied. See `PROGRESS_REPORT_2026-12-24.md`
  for the pushed milestones and the next reproduced manual-event ownership gap.
- December 24 email-log follow-up: application-written email stdout no longer
  includes recipients, message bodies, account-action links or raw provider error
  details. Unconfigured delivery explicitly reports that no message was sent.
  All 14 focused email/session/composed-workflow tests pass. Exceptions still
  propagate; this is not a complete logging audit or proof of delivered email.
  See `backend/docs/email-log-privacy.md`.
- December 24 clip-recovery follow-up: metadata reads have bounded response
  headers/bodies and explicit Retry clip recovery. Retry video preserves local
  playback position within clip bounds/replacement duration, and unseekable or
  too-short media exposes recovery. Seven transport and 23 actual-source page
  checks pass, as do the full frontend reliability/TypeScript checks and a
  network-denied production webpack build. Targeted lint has no errors and one
  existing state-in-effect warning. Browser decoding and real playback remain unverified;
  see `aim-app/CLIP_PLAYBACK_RECOVERY.md`.
- December 24 session follow-up: malformed/out-of-range user subjects return
  controlled authentication errors before database queries. Sessions require
  expiration; inactive accounts cannot log in or reuse old sessions. All 31
  focused session/composed-workflow/roster/review tests pass. Normal login and
  the existing email-verification policy are unchanged; no live accounts were
  modified. The stable, network-denied backend integration run passes all 691
  tests, including the roster, timing and readiness follow-ups above.
  See `backend/docs/auth-session-boundaries.md`.
- December 24 manual-timing follow-up: manual possession additions/edits reject
  invalid timestamp types, negative values, integer overflow and reversed/equal
  ranges. Edits validate against retained endpoints before changing any fields.
  Single timestamps and explicit clearing remain supported; unrelated edits
  preserve legacy timing. All 113 focused boundary/recovery/roster tests pass.
  See `backend/docs/manual-possession-timestamps.md`.
- December 24 roster-import follow-up: optional CSV intake now takes the shared
  team-row roster lock and reloads player fields before reusing a jersey. Exact
  roster POST retries reject ambiguous legacy duplicate jerseys rather than
  selecting an arbitrary player. All 43 focused ingestion/roster tests pass,
  including deterministic two-session import/create/edit races and cached-name
  regressions. No migration or historical-data rewrite is introduced; direct SQL
  bypassing this lock and live PostgreSQL concurrency remain outside the evidence.
- December 24 combined offline baseline: `python3 tools/check_coach_demo.py`
  passed all four checks: 666 backend tests, frontend reliability, TypeScript,
  and 862 ML/worker tests. These synthetic checks do not certify deployment,
  live playback, independently labeled accuracy or a real coach session.
- December 24 release-gate follow-up: `/ready` now resolves every mapped column
  in the four recovery tables introduced by revisions `0019`–`0022`, alongside
  the existing film/upload/shot tables. Missing recovery tables or columns now
  fail with the same sanitized, uncached HTTP 503. The check still uses one
  zero-row SELECT and rolls back; it reads no application rows and applies no
  migrations. All 30 focused readiness, release-probe and deploy-workflow tests
  pass locally. Live PostgreSQL schema, constraints, permissions, storage and
  worker operation remain separate gates.
- The ongoing December 22 coach-demo pass adds `COACH_DEMO_RUNBOOK.md` and
  `python3 tools/check_coach_demo.py`. At its latest completed integration
  checkpoint, all four local checks passed: backend, frontend reliability,
  TypeScript and ML/worker. Six runner unit tests also passed. This command does
  not certify the live release; the gates below are unchanged.
- Backend discovery: 630 tests passed with network access denied and dotenv
  loading disabled, including processing-retry and fallback recovery checks and nine
  deployment-workflow checks using fake HTTP commands.
  Single-use/expired invite retries return an existing membership without spending
  another use; new users remain denied expired/exhausted access. Membership reads
  refresh after failed create/join responses without auto-replaying mutations.
- The combined ML/worker regression suite passes 862 tests with network access
  denied. This does not measure basketball accuracy on additional games.
- Frontend actual-source harnesses: library loading 8, link-import retries 22,
  clip playback 16, unknown points 34, legacy possession values 79, email
  verification 15, auth submission 23, film workspace failure isolation 71,
  team actions 27, team loading 6 checks passed.
- Connected-game contracts now cover stable game-create UUID retries, explicit
  dated-game choice for device upload and link import, and coach/admin linking of
  unassociated film. New backend ledgers require migrations through `0020`.
  The composed synthetic flow verifies keyed creation/import replay, mocked
  worker handoff and association recovery without changing events or segments.
  Final cross-layer review found no actionable findings. PostgreSQL execution,
  real authentication/storage/workers and browser acceptance remain unverified.
- The December 23 recovery pass verifies the authentication deadline work left
  when agent usage was exhausted, plus three composed worker-v5 regressions
  across actual ingestion, review, season and scouting routes. Unknown point
  values and unavailable possession categories survive across those views;
  optional corrections propagate without a required review gate. The legacy
  recorded-possession chart remains a separate scope, not automatic film stats.
  Chat and composed-worker cases execute in fresh offline subprocesses; discovery
  does not initialize their application configuration. The isolation regression
  checks fresh collection plus existing settings, engine and session identities,
  alongside environment and network/dotenv patch restoration.
- Breakdown read failures now expose an explicit read-only retry, with abandoned
  responses ignored. The possession/breakdown harness passes 79 checks. Manual
  correction API regressions reject explicit null labels and shot changes that
  would silently drop a shot from its zone chart.
- Missing holder/timeline evidence now marks rebound/turnover coverage unavailable
  rather than complete zeroes; the worker adapter preserves per-category partial
  coverage. These are evidence-availability fixes, not accuracy improvements.
- Season, scouting and Ask AIM requests now bound stalled response headers/bodies
  at 30 seconds, preserve explicit retry and never auto-replay chat requests.
  Chat citations require current-question fetched shot evidence on ready team
  film with usable timestamps; invalid selected games fail before model/quota use.
- The public landing now renders explicit fictional examples without a backend
  request, uses working CTA destinations and avoids unmeasured service metrics.
  Dashboard help opens an in-app recovery/privacy guide rather than an unverified
  mailbox. Actual-source static-render checks pass; browser navigation, mobile
  layout and live support are not verified.
- The actual multipart transport module passes 27 synthetic recovery tests.
  Upload control requests now bound headers/body at 30 seconds and forward Pause
  cancellation. Uncertain create/complete outcomes retain request/session identity
  for explicit reconciliation instead of automatic POST replay. Independent
  review found a null/malformed error-body parser issue, now fixed with typed HTTP
  status preserved and regression coverage. The combined integration run passed
  all four checks before that final parser fix; its 27 focused tests, full
  frontend reliability chain and TypeScript pass afterward.
  `cd aim-app && npm run test:reliability` runs these and the other frontend
  harnesses without real API calls or file transfers. The December 22 follow-up
  adds processing retry/reconciliation checks and 16 game-list/create regression
  groups, including list retries, independent errors, newer drafts and ID upserts.
- Explicit analysis recovery now uses the existing review rerun endpoint to
  restart absent/failed detection or redraft events from completed tracks, with
  configuration, source/intake, membership and unresolved-worker guards. The
  review UI reconciles successful or ambiguous POST responses with GET, never
  automatically repeats POST, and ignores abandoned responses. Its new
  actual-source regression fails against the previous lost-response behavior.
  Follow-up recovery fixes preserve backend-declared points/coverage during a
  pending/failed rerun while keeping absent output unavailable. Rerun headers/body
  have a 30-second deadline; timeout releases controls and reconciles status.
  Focused tests and independent review pass, without real-browser verification.
  Twelve additional transition cases exercise late load/rerun outcomes after
  team/upload replacement and explicit token remount. Remounting is manual in
  the harness, not evidence of automatic token-change detection in a browser.
- Games and Game film expose each linked film's automatic stats separately from
  manual recorded possessions; multiple films are not silently merged. Manual
  loading/failure does not hide automatic links. Focused tests and independent
  review pass; routing and layout still need a real browser walkthrough.
- Full-film Retry video now retains the last valid playback position, clamps it
  to replacement duration, and retains segment preview stopping after recovery.
  Actual-source workspace tests and TypeScript pass; live signed-media/browser
  seeking remains a separate acceptance step.
- A composed offline API smoke passes account verification/login, team/invite/
  roster setup, game association, multipart replay/completion, actual processing
  service result ingestion, proxy signing and segment-to-clip publication. It
  checks member/outsider/cross-team reads. Email, storage and worker transports
  remain synthetic; see `backend/docs/coach-prototype-smoke.md`.
- Full-game evaluation passes 25 focused tests, including prediction-withheld
  preparation and a frozen-hash-checked prediction join. These are synthetic
  correctness tests, not independent basketball labels or accuracy measurements.
- Application TypeScript and targeted dashboard/API lint passed.
- Offline preflight verified the local migration graph through `0018` and the
  worker entrypoint structure for the selected direct-upload-only configuration.
  It did not load private environment files. The invoking shell lacks required
  database/signing configuration, so its overall preflight did not pass. This
  says nothing about the actual production environment.
- The latest production frontend webpack build passed with network access
  denied, including compilation, TypeScript, all ten static pages and trace
  collection. Telemetry, Sentry DSNs and source-map upload credentials were
  disabled; the public API base was a synthetic loopback URL. This verifies
  the local build, not production environment values or a deployment.
- Incremental PostgreSQL SQL for `0015 -> 0018` generated successfully with
  synthetic settings and network access denied. No database was connected or
  changed; this does not establish the live starting revision or migration safety.

Reproduce the latest frontend build with installed dependencies:

```sh
cd aim-app
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env NEXT_TELEMETRY_DISABLED=1 SENTRY_AUTH_TOKEN= SENTRY_DSN= \
  NEXT_PUBLIC_SENTRY_DSN= NEXT_PUBLIC_BASE_URL=http://127.0.0.1:8000 \
  npm run build -- --webpack
```

## Current live blocker

Local team creation now accepts a creator-scoped UUID request identity, persisted
by revision `0019`. Same-key/payload replays return the original membership;
conflicting payloads and deleted-membership tombstones reject replay. The mounted
frontend retains identity on ambiguous failure, rotates it for new drafts/account
scope or confirmed success, and never automatically repeats POST. Review found
commit-timing and old-account lock issues; both have targeted regressions and
local fixes. The new migration has been authored, not applied to a deployed DB.
Client identity is memory-only: after reload/remount, inspect memberships before
retrying. SQLite tests do not certify PostgreSQL runtime concurrency.
Create/join now bound response headers and bodies at 30 seconds, release local
submission locks after timeout, preserve request identity, and never auto-repeat
POST. Their actual-source deadline harness is part of `test:reliability`;
focused checks and independent review pass.


The December 22 prototype work adds a safe read-only release probe; it does not
supersede the dated observation below. Use
`backend/tools/release_probe.py --base-url HTTPS_ORIGIN --expected-commit EXPECTED_SHA --json`
with the intended deployed backend commit, not necessarily the local HEAD.
The probe checks only liveness/commit and film-database readiness; a pass does
not verify storage, worker access, full-game processing, or statistical accuracy.
See `backend/docs/release-preflight.md` for invocation and limitations.

For independent game validation, `ml/tools/full_game_eval.py prepare-review`
can prepare an unreviewed prediction-withheld annotation packet. `join-review`
checks the frozen reviewed hash and original prediction-input provenance before
joining predictions. Neither supplies human labels nor establishes reviewer
independence or model accuracy. See `ml/docs/full_game_eval.md` before preparing
or joining evaluation evidence.

A December 22 follow-up using bounded unauthenticated requests received no HTTP
response from either public endpoint before timeout. The new release probe did
not pass. This does not establish the deployed commit or current database state,
and does not distinguish a deployment delay, service outage or network-path issue.
The dated HTTP 503 evidence below must not be treated as a new diagnosis.

A single public read-only probe at approximately `2026-12-14T01:06Z`
(December 13 in Los Angeles) observed `/health` HTTP 200, status `ok`, backend
commit `098c484`; `/ready` returned HTTP 503, scope `film_database`, check
`unavailable_or_incompatible`. This is a failed launch gate, not proof that a
specific migration is missing. Connectivity, schema compatibility or cleanup
can produce the same safe response. No private film rows, credentials or
source URLs were requested, and no migration or deployment was performed.

Diagnose the intended production database and its permissions/schema through
the authorized release procedure before changing live state. Do not disable
the readiness check, assume the shell's database is production, or blindly
apply migrations to explain away this result. The probe is point-in-time
evidence; recheck after the diagnosed problem has been addressed.

A separate, explicitly read-only check of the locally configured database
observed migration marker `0015`. Catalog-only queries also found the import
columns (`game_upload.import_job_id`, `import_started_at`), all five replay-table
columns and `shot_event.point_value_source` absent from its visible schema.
The sessions verified read-only transaction mode, used statement/lock timeouts,
then rolled back and closed. No application film data was selected or modified.
This database has not independently been identified as the running backend's
production target. The evidence is consistent with the failed readiness gate,
but does not by itself prove that deployment's exact failure cause.

The next operational action is to confirm the intended target and authorize its
reviewed migration rollout through `0023`, not to keep changing statistical
thresholds or bypass readiness. Migration SQL was only generated offline; it
has not been executed against either the configured or production database.

## Required before inviting pilot coaches

1. **Compatible release:** verify migrations through `0023` in the actual target
   database through the reviewed migration procedure. Drain incompatible old
   writers. Serve compatible readers before publishing version-5 worker events.
   Confirm the deployed frontend, backend, and Modal worker versions together.
2. **Backend readiness:** confirm the expected commit on `/health` and the scoped
   `film_database` compatibility response on `/ready`. The deploy workflow now
   requires both. This does not prove the entire pipeline is available.
3. **Storage and worker access:** verify R2 credentials, CORS, signed playback,
   incomplete-multipart lifecycle, Modal secrets/functions, codecs, disk capacity,
   and timeouts. Frontend/backend credentials do not establish worker access.
4. **One full authorized game:** as an ordinary coach, sign in, choose the correct
   team, upload film, leave/reopen the page, observe processing, play the result,
   and inspect stats/coverage. Check time alignment at the beginning and end.
   Do not reuse development metrics as a pass criterion for model accuracy.
5. **Failure recovery:** interrupt a direct upload and resume it; retry after an
   ambiguous import response when link import is enabled. Confirm no duplicate
   library row for the same acknowledged request. Check failed processing has
   actionable feedback and that a failure in clips does not hide available film.
6. **Authorization and corrections:** verify a non-member cannot access the
   film, clips or stats; verify intended member/coach permissions. Optionally
   correct a shot and confirm cross-view totals update without silently turning
   unresolved field goals into two points. No review-completion gate is required.
7. **Operational ownership:** choose a small pilot cohort, identify who handles
   failed jobs/storage cleanup, and establish support and rollback procedures.
   Record outcomes without signed URLs, credentials or private video in Git.

## Optional link intake gate

Direct upload is a valid pilot scope. Enable link import only after its separate
configuration and authorized-provider checks pass. A private Hudl team account
or ordinary watch link is not, by itself, a supported downloadable source.
Verify the actual supported direct-download path without the coach first
downloading the large file to a laptop. Do not advertise universal Hudl sync.

## Separate gate for automatic-stat accuracy claims

Obtain additional independently reviewed games and measure shot detection,
make/miss, 2/3-point availability, team/player identity, and supported possession
events on a declared evaluation cohort. Include missed attempts, not only known
detected shots. Existing cached/development agreement and synthetic correctness
tests are not independent generalization evidence. Keep assists/steals hidden
and retain explicit unknown/partial coverage until supported.

See `backend/docs/release-preflight.md`, `backend/docs/point-value-availability.md`,
`backend/docs/film-import.md`, and `aim-app/LINK_IMPORT_RELIABILITY.md` for contracts
and operational limitations. No live verification or deployment is performed by
this document.
