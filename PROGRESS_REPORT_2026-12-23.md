# AIM progress report — December 23, 2026

## Bottom line

AIM has a substantial implemented coach workflow and a locally testable
prototype. It is not yet a verified live coach pilot or a validated automatic
full-box-score product. The most recent work improves recoverability, honest
data coverage and end-to-end software contracts; it does not constitute new
model training or a demonstrated basketball-accuracy increase.

Two agents reached the provider usage limit during the previous run. Their
saved authentication and composed-worker-test changes were recovered and the
current combined local regression runner subsequently passed. No deployment,
database migration, model download or new training run was performed in this
multi-agent push. Changes remain uncommitted in the shared checkout.

## Answers to the four AIM questions

### 1. What was trained, and how much footage was labeled?

The main trained component is a fine-tuned **YOLOX-M object detector**, initialized
from pretrained COCO weights, with four classes: **ball, player, referee and rim**.
It is more accurate to call this basketball object detection than only player
detection. There are local v1–v4 detector checkpoints and saved training summaries.

There is **not a separately trained full-court model in the current 2/3-point
path**. That component uses image geometry and rules: rim-normalized frames,
painted-line/arc evidence and the shooter's takeoff position. A separate
ResNet18 jersey-number prototype also has saved all-game and cross-game models;
its labels are OCR-derived, not independent human identity ground truth.

The current exported detector dataset contains:

| Split | Frames | Annotated boxes | Footage sources |
| --- | ---: | ---: | --- |
| Training | 767 | 8,572 | 367 Ontario Christian frames; 400 NoLimit/DRIVE frames |
| Validation/development | 44 | 585 | Menlo-Atherton frames |
| Total | 811 | 9,157 | Three game-film sources |

Training sources contain approximately **99.4 minutes of video in total**.
That does not mean 99.4 minutes were exhaustively labeled: labels are sampled
still frames. Files establish annotated counts, not how many boxes the user
personally drew versus accepted/corrected prelabels. Do not claim all 811 frames
were training inputs or all boxes were personally hand-drawn. Historical
checkpoint-by-checkpoint membership is not fully reconstructed from the current
export.

Evidence: `ml/train_modal.py`, `ml/classes.yaml`, `ml/games.yaml`, the two current
COCO annotation JSONs under `ml/data/dataset/annotations/`,
`ml/docs/detector_data_audit.md`, `ml/tools/three_point.py`, and
`ml/tools/jersey_model.py`.

### 2. Before and after: what improved?

There are several different kinds of evidence; they must not be collapsed into
one headline accuracy percentage.

**Historical training:** saved best validation COCO AP records are 0.402, 0.598,
0.642 and 0.808 for v1–v4. Dataset membership and evaluation conditions changed,
so these are not a controlled same-holdout before/after comparison or proof that
real-game accuracy doubled.

**Fresh local detector baseline:** the November 12 run evaluated the local v4
checkpoint on all 44 current development stills at fixed worker class cutoffs.
It matched 382/408 player labels (93.63% recall), 21/27 ball labels (77.78%),
100/108 referee labels (92.59%) and 42/42 rim labels (100%). These are agreement
with existing annotations on one development camera, not untouched-game recall
or full-game stat accuracy. The small ball/rim samples and incomplete annotation
adjudication matter.

**A controlled scoring-logic fix:** frozen cached-track replay on Riordan
improved matched scoring events from **51/61 to 52/61**, recovering a distinct
quick putback without losing prior matches. Mitty stayed **43/53**. Seven
unmatched predicted makes remained in each game. This comparison skipped
film-based 2/3 classification, so it does not establish total-points accuracy.
Both games influenced development.

**Concrete software improvements in this push:** missing possession evidence no
longer becomes complete zero rebound/turnover totals; shot corrections cannot
silently erase active shots from zone charts; stalled reads and authentication
reach usable recovery states; and clickable chat citations must refer to fetched
shot evidence. These are demonstrated correctness/reliability improvements, not
new measured model-accuracy gains.

Evidence: `ml/runs/v*/summary.json`, `ml/docs/local_detector_baseline.md`,
`ml/docs/points_accuracy.md`, `ml/docs/possession_coverage_integrity.md` and the
corresponding regression tests.

### 3. How was it tested, including unseen games?

- The current detector export separates two training-film sources from Menlo
  development/validation frames. Historical comments describe Menlo as unseen,
  but it has since been used for checkpoint selection/development; it is not a
  pristine untouched holdout, and historical membership is not fully certified.
- Mitty/Riordan film, scoreboard comparisons, targeted visual review and frozen
  cached-track replays diagnose shot/point/rebound/identity behavior. Both games
  influenced development, so they cannot prove unseen-game generalization.
- Source-rate and blind model film-review experiments inspect temporal evidence.
  Model review is provisional, not independent human adjudication, and sampled
  windows do not establish complete full-game event recall.
- Software regressions use synthetic inputs, in-memory SQLite, actual application
  routes/services and frontend source harnesses, with external email/storage/
  worker/model transports mocked. Python/OS network guards and disabled backend
  dotenv loading prevent the local regression run from touching live services.
- The full-game evaluation tooling supports prediction-withheld review packets,
  reviewed intervals, explicit unknowns and frozen provenance before joining
  predictions. That tooling exists; a new independently adjudicated full-game
  cohort and its accuracy results do not yet exist as verified release evidence.

Current completed local checkpoint: **630 backend tests**, **862 ML/worker
tests**, all frontend reliability harnesses, application TypeScript, and six
root-runner tests pass. These numbers are software tests, not labeled basketball
events or accuracy samples. A fresh production frontend webpack build also
passed on December 23, including TypeScript, ten static pages and trace collection
under OS network denial; telemetry/Sentry credentials were disabled and the API
base was synthetic loopback. This verifies the local build, not deployment.

### 4. What still does not work reliably / what is the real bottleneck?

**The testing gap is not mostly solved.** We have stronger test infrastructure,
but not independently established full-game generalization or measured
coach-time savings.

The main vision bottleneck is **temporal identity and event evidence**, not just
drawing boxes around players: track continuity through pans/occlusion/crossings,
which player actually controlled the ball, the shooter/takeoff location, whether
a physical rim event was a live/countable make, and distinguishing a rebound
from a touch, dead ball or restart. A plausible false make can contaminate both
assist and rebound opportunities downstream. Increasing tracker retention or
sampling more frames alone has not demonstrated a safe general fix.

Specific open limits include missed/invented scoring events, uncertain 2/3-point
values, unreliable automatic player credit, weak possession evidence, and no
independently validated assists. Assists/steals/pace remain unavailable rather
than being presented as proven outputs. Confidence tiers are not calibrated
accuracy probabilities. No full automatic box-score claim is justified yet.

Separately, the **live product bottleneck** is deployment/readiness: confirm the
actual database target, authorize its reviewed migrations through `0021`, verify
compatible frontend/backend/worker versions, and exercise real email, R2 uploads,
CORS, worker processing and signed playback. Previous public readiness failures
and timeouts are dated observations, not a fresh diagnosis of today's service.

This is the current substantive reason for further research/validation work.
No Wright Scholar paragraph was changed.

## What the product already implements

- Account registration, login and one-use email verification; team creation,
  invitations, membership controls and optional coach-managed rosters.
- Games and explicit film association; direct multipart MP4/MOV upload,
  mounted-session pause/resume, replay protection and library status recovery.
- Server-side processing orchestration, ready-film playback, selected film ranges,
  segment preview and published team clips.
- Automatic draft event views, shooting breakdowns, explicit point/play coverage,
  optional corrections, season aggregation and selected-game scouting reports.
- Team-scoped Ask AIM with available-data tools and filtered timestamp citations.
- Responsive dashboard navigation, a usable public entry page and in-app pilot
  help/recovery guidance.

Implementation plus local tests is not proof that all of these work in the
deployed environment. Legacy manually recorded possession charts also remain
a separate data scope from automatic film-event stats; their navigation and
labeling need to keep that distinction clear.

## Progress since the start of the latest multi-agent push

The starting checklist recorded 568 backend tests and 852 ML/worker tests.
The current verified checkpoint records 630 and 862 respectively, plus expanded
frontend and runner checks. More importantly, actual behavior changed:

1. Recoverable initial breakdown loading with read-only retry and stale-response
   cleanup; the possession/breakdown harness expanded from 70 to 76 checks.
2. Safer persisted shot correction: null labels and zone-erasing changes reject
   without partially mutating the record; composed tests verify valid totals.
3. Evidence-aware worker rebound/turnover coverage instead of misleading zeroes.
4. Bounded season/scouting/chat requests, readable HTTP/JSON errors, preserved
   cancellation/drafts and no automatic replay of potentially costly POSTs.
5. Selected-chat-game validation before model/quota use; citations restricted to
   current-question fetched, live team shots with usable film offsets.
6. Functional landing CTAs, no backend wait for fictional examples, honest feature
   copy and a help route replacing an unverified support mailbox.
7. Recovered authentication deadlines and ambiguity guidance from the interrupted
   agents: auth checks expanded 17 to 23; verification checks 12 to 15.
8. Three composed worker-v5 tests exercise actual ingestion and review/season/
   scouting propagation, optional correction, unavailable values and denial paths.
9. Fixed chat-test import patch leakage and added a fresh-process collection
   isolation regression. Follow-up review found cached application settings and
   database bindings still survived those temporary patches. Chat and composed
   worker cases now execute individually in fresh, offline subprocesses, retaining
   all 17 test cases without importing the application during parent discovery.
   The strengthened regression also checks existing settings/engine/session
   identities; all 18 focused tests pass. This fixes test isolation, not production
   functionality or model accuracy.
10. Added a one-command verifier, a 15-scenario coach acceptance runbook and
    clearer migration-target/release instructions.
11. Added explicit navigation from Games and the film library to each linked
    film's automatic stats and plays, while retaining separate manual game
    possessions. Multiple films stay separate; manual loading/failure does not
    hide automatic review links. The implementation agent reports passing offline
    reliability, TypeScript and scoped lint. Independent navigation review found
    no actionable regressions; its focused navigation, all 79 manual-possession
    checks and all 16 game-list race groups pass. This is not browser validation.

### Follow-up work in progress

Upload-recovery review identified stalled control requests that can trap Pause/
Resume. Their fix now forwards cancellation, bounds response headers/body and
retains request/session identity for explicit recovery after uncertain outcomes.
Independent review found one null/malformed error-body parser issue; the follow-up
fix preserves typed HTTP status and brings transport coverage to 27 passing tests,
with the complete frontend reliability chain and TypeScript passing afterward.
Combined verification passed all four checks before that last parser-only fix,
and a fresh production build passed before it as well.
The separate
review recovery fix now preserves backend-provided scores during pending/failed
reruns, retains unavailable values when output is absent, and bounds rerun POST
headers/body with reconciliation instead of automatic replay. Focused recovery,
all 34 unknown-points checks, shared request checks and TypeScript pass according
to the implementation agent. Independent review found no concrete defects, and
the full frontend reliability/TypeScript checkpoint passed before the newest
upload changes. Twelve additional scope-transition cases now pass, exercising
late load/rerun outcomes after team/upload replacement and explicit token remount;
the harness manually remounts rather than proving browser token detection.
These are code
findings and synthetic regressions, not live-session observations.

A further playback review found that explicit video retry reset full-game
position to zero. The workspace now remembers the last valid position, captures
it before media removal, and restores it after replacement metadata with duration
clamping. Its declarative time-update handler retains segment-preview stopping
after replacement. Actual-source cases cover 45-minute recovery, shorter media,
invalid time readings and the recovered preview boundary. Focused tests and
TypeScript pass; scoped lint has zero errors and three existing effect warnings.
Full frontend reliability and TypeScript integration also pass afterward.
Browser seeking remains unverified.

Team setup review found two response-loss gaps. Invite acceptance now returns an
existing membership before checking active-invite expiration/use exhaustion, so
a successful single-use acceptance can be retried without spending another use.
Inactive/missing invites remain rejected; new users still cannot join expired or
exhausted invites. All 15 invite checks and full backend validation (582 tests)
pass. Failed create/join responses now also trigger a read-only membership refresh
without replaying the mutation; the 16 team-action checks and TypeScript pass.
This refresh can reveal accepted work but does not make Create team idempotent.

The team-creation replay fix is now implemented locally: optional UUID request
identity is persisted per creator by new migration `0019`. Repeated matching
requests return the original membership; payload conflicts and deleted-membership
tombstones reject replay. Legacy unkeyed clients retain their previous behavior.
The mounted frontend retains the key after ambiguity and rotates it after
confirmed success, changed draft or account scope. Independent review found two
frontend gaps (passive-effect scope timing and old-account lock ownership), both
now fixed with targeted tests. All 27 frontend action cases pass; backend focused
creation/migration checks pass. Backend integration now passes all 596 tests after
updating the migration-head assertions; frontend reliability/TypeScript passed
before the final deadline harness was wired. No migration was
applied to a deployed database. The client key is memory-only, so inspect existing
memberships after remount/reload before starting a new creation. SQLite contention
tests and PostgreSQL DDL compilation do not certify PostgreSQL runtime concurrency.
Local preflight now requires revision `0019` columns; its 30 checks pass. The
film-only `/ready` contract remains intentionally unchanged, not a full schema
or release certification.

Create/join requests now have a 30-second header/body deadline with explicit
uncertain-success guidance. They keep the supplied request identity and never
automatically repeat POST. The deadline harness and all 27 upload regressions
pass; independent shared-helper review found no defects. The new harness is
wired into frontend reliability. The complete wired frontend reliability chain,
TypeScript, and fresh production webpack build all pass after the final changes.

### Connected-game follow-up

A further audit identified response-loss duplicates in game creation, no explicit
choice between repeated matchups on different dates during intake, and optional
link import retaining a stale loading status after a team switch. Game replay
identity and explicit team-scoped frontend selection are now implemented locally;
backend support now carries the selected game through optional link import too.
Their live behavior is not yet verified.

The existing-film recovery backend is implemented without a new column:
coach/admin members can explicitly link, relink or unlink a team-owned film to a
team-owned game. Foreign/missing resources share scoped 404 responses. Eight
focused tests and 20 existing association tests passed. Independent review found
no actionable backend findings; all eight focused cases also passed in review.
Parent test discovery now isolates this suite's application initialization.
Frontend recovery wiring is implemented for unassociated films only, restricted
to coach/admin UI. A failed bounded PATCH performs one bounded GET reconciliation
without automatically replaying the mutation. Backend relink/unlink exists but
is not currently exposed by the library action.

Game creation now has durable actor/team-scoped replay identity through locally
authored migration `0020` (parent `0019`): matching retries return the original
game, conflicting payloads and deleted-game tombstones return 409, and no-key
clients retain legacy behavior. Fifteen new cases and 34 existing game cases
passed; independent review found no actionable findings. Runtime concurrency
coverage is SQLite, not PostgreSQL. Local preflight now requires the new table's
columns. Nothing has been applied to a live database. An intermediate integration
passed 620 backend tests, the expanded frontend reliability chain and TypeScript.
Frontend game-create UUID, selection and association checks pass. The subsequent
import-selection run passed 628 backend tests; final combined backend discovery
passes **630 tests**, including replay-after-relink and the composed workflow.
The expanded frontend reliability chain and TypeScript also pass after the final
scope/identity fixes; ML/worker remains 862 passing tests, and all six root-runner
tests pass. Targeted ESLint and a fresh final production webpack build pass.

Explicit import selection validates strict positive integer IDs and home/away
team eligibility before creating or replaying an upload. Omitted/null selection
retains the historical fingerprint and normal unique-only matching. Selected
game changes conflict on the original request key; replay after later relinking
or unlinking returns the same upload without reverting that deliberate change.
Nine focused import-selection cases, the expanded isolation check and a fresh
composed workflow pass.
The composed case covers dated-game creation/replay, chosen-game import/replay,
mocked worker handoff, coach recovery preserving events/segments, and member and
outsider rejection. These are synthetic contracts, not real upload or JWT tests.

Optional link-import requests now have a 30-second response header/body deadline,
retain the existing request key and never automatically repeat POST. Focused
deadline checks pass. The team-switch loading-state fix is now implemented:
commit-phase scope invalidation releases an unresolved import's local status and
lock, while old cleanup cannot release a replacement request's lock. Direct
upload locks and sessions are preserved. All 22 actual-source import cases pass,
including execution of the real scope callback rather than a manual test-only
status reset. Scope review found one additional preparation-time exception leak;
UUID/payload preparation now runs inside failure handling before acquiring the
lock, with a throwing-UUID regression. Two further cases preserve request identity
when stale acknowledgements arrive after a scope switch or during a replacement
request's ambiguous failure. Independent final cross-layer review found no
actionable findings in the current source. Direct device upload remains the
default demo intake path. Validation remains offline, under network denial.

### Roster and clip recovery follow-up validated offline

A subsequent audit found unbounded roster/segment/publication requests, duplicate
segments/clips after a committed response was lost, and stale rows after a
successful clip deletion lost its response. These fixes are implemented locally:

- Roster/segment/clip requests have 30-second header/body deadlines and preserve
  typed HTTP failures. No write is automatically repeated. Fifty-nine focused
  transport checks pass, including malformed error bodies and empty DELETE.
- Roster uncertainty performs one bounded read-only refresh and acknowledges
  only matching saved values (and the original player ID for edits). Otherwise
  it retains the draft and explains uncertainty; locks release. Focused recovery
  checks and independent scoped review pass.
- Clip deletion reconciles against the scoped list, removing only confirmed
  absence. Still-present or unconfirmed results retain the row and useful error.
  Scope-owned locks suppress duplicate clicks and stale cleanup. Focused checks
  and independent review pass.
- New local migration `0021` (parent `0020`) persists segment and publication
  request identities. Matching retry returns the original ID, changed intent or
  deleted result returns 409, and a fresh key permits an intentional identical
  range. Empty-body/no-key legacy publication remains supported. Eighteen
  isolated SQLite checks pass; no PostgreSQL runtime or live migration was run.
- Editor save/publish retains in-memory UUIDs across ambiguous retries. Review
  caught mounted token changes not being observed; commit/interaction checks and
  storage/focus synchronization now invalidate prior account data, intents and
  locks. Mounted account-transition regressions and independent re-review pass.
- A replay range finding was reconciled explicitly: saved segment/clip results
  must still fit the current film duration. Publication retries recover their
  original clip rather than re-publishing an edited source segment. The new
  shortened-duration case passes without inserting any additional rows.

Preflight now requires the authored `0021` migration columns. The expanded
combined runner passed all four local checks, including 649 backend tests,
862 pipeline tests, frontend reliability and TypeScript. The offline production
webpack build also passed. These are local checks, not deployment certification.

A subsequent invitation audit found an unbounded generation request and stale
team-action results after sign-out before navigation unmount. Invite generation
now has a 30-second header/body deadline with uncertainty guidance and no POST
replay; the expanded mutation transport harness passes 66 checks. A timed-out
invite may already exist: no same-code retry or revocation guarantee is made.
Sign-out guards now reject stale-token submissions and suppress pending team
action success/errors after stored-token removal or replacement, including before
navigation unmount. All 45 actual-source action checks pass. Independent review
found no concrete defects; the expanded frontend reliability and TypeScript
runner passed both checks. These remain mocked/offline, not mounted-browser tests.

## Distance to a demo

### December 24 correction recovery under integration

An offline audit reproduced unbounded correction requests and found that deliberate
retries after lost confirmations could duplicate manual/review additions or reverse
a committed team swap. Manual writes now have bounded transport waits; review
mutations have header/body deadlines and uncertain-success guidance. No write is
automatically replayed. Unresolved intent UUIDs and their original payloads now
persist in session storage under opaque WebCrypto-derived scope keys; raw tokens
are not stored. Same-tab reload/remount and advancing playback preserve retries.
Different manual drafts cannot silently replace unresolved additions; an explicit
warned abandonment action requires inspecting saved data first. Clearing storage,
closing the session or abandoning an intent loses this protection.

Authored migration `0022` follows `0021` and persists operation-scoped identities
for possession/shot/play additions and swaps. Matching keyed addition retries
recover the original resource; swap retries do not toggle again. Ten isolated
SQLite checks pass. Preflight now requires the ledger columns and rollout docs
require `0022`; no live migration or PostgreSQL runtime test was performed.
The first expanded run passed 660 backend tests, 862 pipeline tests and
TypeScript, but frontend reliability failed while concurrent intent-helper
imports were not yet integrated into its mocks. It is not an all-green checkpoint.
Six runner unit tests pass. Review additionally identified refresh losing UUIDs,
playback advancing addition payloads, and development mock mode leaking across
scopes. Session-persisted frozen intents and page/harness integration are implemented;
API mock selection is now scope-specific and ambiguous possession transport/body
errors explain possible success. A backend concurrency review led to upload-row
serialization for event swaps and related writers, plus strict swap-body fields.
Six additional isolated migration/serialization regressions pass, including actual
SQLite upgrade/downgrade and constraint/deletion behavior; the 100-test focused
backend group passes. The final frontend reliability/TypeScript rerun passes both
checks. The expanded backend rerun and current production build remain pending.

### December 24 film recovery follow-up

Film processing retry and deletion now have 30-second transport deadlines,
including applicable success/error bodies. Timeout guidance acknowledges possible
server success; no mutation is automatically replayed. The expanded transport
harness passes 80 checks, including empty successful film DELETE. Failed film deletion makes one bounded scoped GET;
only its typed 404 confirms absence and removes the row. Other results retain
the row and explain uncertainty. Per-upload scope-owned locks and regression
checks cover duplicate clicks and stale completions. Focused checks and
TypeScript pass. Independent review found no concrete runtime defect, but caught
a workspace transport fixture missing the newly required abort/timer globals.
That fixture is corrected and its processing reconciliation checks pass. The
expanded frontend reliability and TypeScript runner passes both checks, and the
December 24 network-denied production webpack build passes. These checks do not
verify a deployed backend, real browser playback or real-film accuracy.

Read-only backend inspection found no definite duplicate processing launch from
HTTP response loss: processing/ready retry responses do not schedule another
task. External worker acceptance followed by claim-commit/process failure remains
a separate durability caveat, not an exactly-once guarantee or a verified live bug.

| Milestone | Honest current status | What would establish it |
| --- | --- | --- |
| Local engineering prototype | Implemented and regression-testable | Current local checks; not a live coach session |
| Guided real-film coach demo | Not yet verified | Compatible live release plus one authorized full game through upload, processing, playback and available stats |
| Unassisted small pilot | Not ready to certify | Guided flow plus recovery, permissions, mobile/browser checks and an operational owner/support path |
| Reliable low-review automatic full box score | Research/validation still open | Independently adjudicated unseen full games, complete event-recall evaluation, reliable identity/control and acceptable error/coach-burden measurements |

There is no defensible percentage-complete or fixed ETA from passing tests.
We are past basic application scaffolding; the next demo decision is a real
release-and-full-game exercise, not another mock screenshot. The trustworthy
full-box-score objective remains substantially harder than demonstrating the
film workspace and draft shooting features.

The user still needs to identify/confirm the intended pilot deployment/database
and authorize any reviewed migration rollout before live mutation. Keep all
credentials, private film and signed URLs out of Git. Continue local integration
and clarity work while waiting; do not bypass readiness or make coach review
mandatory to hide extraction gaps.
