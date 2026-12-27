# AIM progress report — December 26, 2026

## Current milestone

Completed the pending manual-event ownership integration. New manual and CSV
possessions retain their authorized team, so playerless non-shot events remain
visible, editable, deletable and countable in the correct team workspace.
Clients cannot supply a different owner. Legacy unassigned rows are not guessed
from their creator or the home side; contradictory owner/player records are
excluded from team queries. Automatic film-level statistics remain separate.

Authored migration `0023` adds nullable ownership without a backfill. Readiness
and release preflight require the new column. Independent review also reproduced
a SQLite batch-migration hazard that deleted clip references and nulled durable
replay targets. Upgrade and downgrade now reject foreign-key-enabled SQLite
recreation before schema changes. Isolated fixtures verify preserved references,
integrity checks and restored foreign-key enforcement. PostgreSQL DDL remains
additive; no live migration has been run.

## Verification

- The combined offline checkpoint passes all four checks: 711 backend tests,
  frontend reliability, TypeScript and 862 ML/worker tests.
- All four migration-specific tests pass after the SQLite safety fix. The
  final backend integration rerun also passes all 713 tests.
- The network-denied production frontend webpack build passes.
- Offline PostgreSQL SQL for `0015 -> 0023` renders with private dotenv loading
  and network access disabled. No database connection or SQL application occurs.

These are local correctness and integration checks, not measured basketball
accuracy, live PostgreSQL concurrency or coach/browser acceptance.

## Release-workflow follow-up

The Render deploy-hook POST previously had no curl deadline, treated redirect
responses as success and printed raw curl/provider errors. It now makes one
HTTPS-only request with five-second connection and 30-second total timeouts,
accepts only 2xx, and emits sanitized failures without automatically retrying an
ambiguous mutation. Inspect provider state before manually retrying a timeout.
Five regression checks fail against the prior workflow; all 12 hook/readiness
workflow tests pass after the change, using fake HTTP commands with network
access denied. No actual deploy hook was invoked by those tests.

## Manual correction follow-up

Removing a player from a non-shot event previously returned an erroneous
"Player is not on this team" response, even though unassigned team events are
supported. Explicit corrections now retain existing ownership, or record the
authorized team before clearing a legacy event's player. The event remains
visible and deletable without inventing a player. Shots still require a shooter;
rejected corrections save none of the submitted fields. All 33 focused ownership
and game-boundary tests and the final 719-test backend integration run pass. This replaces
the old blanket rejection guard with retained ownership, not guessed attribution.

## Player identity and publication follow-up

Recorded-event player insights now count by roster ID instead of name, so
same-name teammates no longer have their involvement counts merged. Additive
player ID and jersey fields distinguish those records without changing team
totals or claiming automatic video attribution.

Worker and manual-shot inputs now reject player numbers outside signed 32-bit
storage bounds before persistence. A completed malformed worker result previously
raised an SQLite integer overflow and remained running across repeated polls.
It now becomes a recoverable event error, clears the completed job ID and retains
prior results. Null and normal numbers remain supported; this is a storage limit,
not a basketball jersey rule. No migration is needed.

Verification passes: 727 backend tests, frontend reliability, TypeScript and
862 ML/worker tests. The first combined process was interrupted during the
ML/worker suite; that suite was rerun successfully on its own. All execution
was offline and synthetic. See `backend/docs/stat-identity-boundaries.md`.

## Raw worker JSON follow-up

A separate synthetic collector reproduction found that unsupported raw metadata
could still pass event validation, fail JSON persistence and leave the completed
job running across repeated polls. Worker payload validation now checks finite
JSON representability for the full raw result before replacing drafts. Invalid
metadata, event evidence and cyclic containers take the existing sanitized error
path; prior results remain intact. Valid nested JSON is preserved unchanged.

All 111 focused tests and the final 731-test backend suite pass with network
access denied. The previous schema reproduces six failing checks and three
serialization errors in the new tests; the valid-data control passes. Frontend
and ML/worker files are unchanged from the prior passing checkpoint. This is
failure containment, not new model-accuracy evidence. See
`backend/docs/worker-json-publication.md`.

## Published clip context follow-up

Clip context previously depended on links captured only at publication. A coach
logging an event afterward, moving an event into the clip's range, or associating
the source with a game later could refresh indefinitely without seeing it.
Hydration now reads current overlaps in the authorized source-consistent game.
It preserves existing range, team and player-label safeguards and does not write
or commit during GET requests. Publication-time link rows are not rewritten.

Three new route-level regressions reproduce four prior failures. All 93 focused
clip/ownership/association/replay tests and the final 734-test backend suite pass
offline. There is no API schema change, migration, backfill or new attribution
claim. Large-cohort performance and live acceptance remain unverified. See
`backend/docs/clip-association.md`.

## Visible holder-color evidence follow-up

The possession reader could label the last image row as floor when the player's
feet were at or beyond the frame boundary. A synthetic control shows that this
fabricated floor sample can erase a clear jersey pixel vote. Floor crops now
stay within visible bounds; empty floor evidence remains absent without losing
valid torso evidence. In-frame crops, thresholds and event rules are unchanged.

Four new tests reproduce five prior failing checks; all 47 focused checks and
866 ML/worker tests pass offline. A read-only census of 1,322 Mitty and 1,622
Riordan cached holds found zero empty visible floor regions, with all four
tracks/cache input hashes unchanged. This improves boundary correctness but
establishes no accuracy gain on those games. No inference, real-film decoding,
cache rewrite or training was performed. See `ml/docs/holder_floor_visibility.md`.

## Rejected clip events and honest context labels

Explicitly rejected manual/CSV events previously remained in clip context and
player counts. Hydration and new publication snapshots now omit rejected events;
reconfirming an event restores it on refresh without rewriting historical links.
Pending entries remain usable and carry an optional review-status field. The
clip UI labels them Unreviewed and describes counts as recorded events rather
than ball touches or full-game statistics. Older response shapes remain readable;
automatic film-event scoring and coach permissions are unchanged.

The complete offline checkpoint passes all four checks: 736 backend tests,
frontend reliability, TypeScript and 866 ML/worker tests. Focused checks include
74 backend tests and 25 actual-source clip UI checks. The production webpack
build passes with network access denied, dotenv loading bypassed and font
responses mocked; this does not verify browser font rendering. Targeted lint has
zero errors and the existing clip-page effect warning. See
`backend/docs/clip-association.md` and `aim-app/CLIP_PLAYBACK_RECOVERY.md`.

## Main priority and remaining work

The separate made-event evaluation now also preserves unresolved scoring:
exact totals are unavailable instead of silently assigning two points to an
unknown made basket. CLI/JSON report known subtotals and coverage without
changing event detection metrics. This is another measurement-integrity fix,
not evidence of better model accuracy or new game labels.

Latest model-evaluation follow-up: `three_point_eval` no longer converts unknown
point values into correct twos. Synthetic regression controls reproduce the old
inflation; reports now expose overall/labeled prediction coverage and explicitly
separate resolved-only accuracy from all-label correctness. All 873 ML/worker
tests pass network-denied. This changes evaluation honesty, not model predictions;
historical accuracy claims require re-evaluation. No cache/label or classifier
changes were made. See `ml/docs/three_point_evaluation_coverage.md`.

1. Confirm the intended deployment and database independently, then have the
   authorized operator review backups, migration costs and rollout through
   `0023`. Local configuration is not evidence of the production target.
2. Verify compatible frontend/backend/worker versions, email delivery, storage
   CORS/lifecycle, worker credentials and signed playback on that target.
3. Complete one authorized full-game coach walkthrough: sign in, choose the
   correct team/game, upload, leave and return, process, play, inspect statistics,
   optionally correct, and recover from failures. Check member/outsider boundaries
   and mobile behavior. Review must remain optional.
4. Establish a usable authorized Hudl transfer path. Direct-download MP4/MOV
   import is not ordinary Hudl watch-page import; team access alone has not been
   shown here to remove the coach's download/export burden.
5. Evaluate independently labeled unseen film, complete event recall and coach
   correction burden before claiming reliable automatic full box scores. More
   synthetic tests do not establish model accuracy; assists/steals stay hidden.

## Publication boundaries

Verified source checkpoints may be pushed to GitHub as authorized. Backend
pushes to `main` can trigger the existing Render deployment workflow; a push is
not proof that deployment succeeded. That workflow does not apply migrations.
No live migration, paid inference/training, private-film upload or manual
deployment was performed in this pass. Live acceptance remains outstanding.
