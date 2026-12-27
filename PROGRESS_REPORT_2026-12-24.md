# AIM progress report — December 24, 2026

## Current position

This pass continues coach-demo reliability and release readiness, not model
training or an independently measured basketball-accuracy improvement. The
completed milestones below are committed and pushed to GitHub `main`.
No production database migration, private-film upload, live worker invocation
or manual deployment was performed.

## Completed milestones

- `6173b07`: optional CSV roster imports now use the shared team-row write lock
  and reload current player names before matching jerseys. Exact roster POST
  retries reject ambiguous legacy duplicate jerseys. Deterministic offline
  import/create/edit races and stale-name regressions pass.
- `1c0f25a`: manual possession timestamps reject invalid types, negatives,
  integer overflow and equal/reversed ranges. PATCH checks retained endpoints
  before changing fields. Partial timestamps, explicit clearing and unrelated
  edits of legacy rows remain supported.
- `19e5c0d`: sessions require expiration and canonical bounded user IDs;
  malformed subjects fail before user queries. Inactive accounts cannot log in
  or reuse prior sessions. Active-account login and the existing email
  verification policy remain unchanged.
- `d812ba7`: clip metadata reads have bounded headers/bodies and explicit retry.
  Video retry restores the last valid local position within clip/replacement
  duration bounds. Rejected seeks, removed players and too-short media have
  regression coverage. No automatic playback or request replay is introduced.
- `f1160b6`: application email stdout no longer prints recipients, message
  bodies, account-action links or raw provider exception details. Missing
  delivery configuration explicitly reports that the message was not sent.
  Downstream exception/access/provider logging remains a separate audit.

The preceding readiness milestone `e944b69` also checks mapped recovery-table
columns through authored revision `0022`. The migration guide now reflects
that expanded zero-row readiness query. Column resolution is not proof of
constraints, indexes, migration history or runtime concurrency.

## Verification evidence

- The final combined offline run passes all four checks: 696 backend tests,
  frontend reliability, TypeScript and 862 ML/worker tests. The 14 focused
  email/session/composed-workflow tests also pass.
- The updated frontend reliability suite and TypeScript pass. Clip-specific
  checks include seven actual-source transport cases and 23 mocked-hook/media
  page cases. Targeted lint has no errors and one pre-existing effect warning.
- The network-denied production webpack build passes, including all ten static
  pages. This is not a deployment or a real-media/browser walkthrough.
- Offline PostgreSQL SQL for `0015 -> 0022` renders successfully with private
  dotenv loading disabled and network access denied. The output was inspected
  for the required recovery tables and point-value provenance. No database was
  connected or changed; this does not identify the intended live starting head
  or establish migration lock/cost safety.

## Ownership follow-up (completed locally December 26)

An offline API reproduction confirmed that a playerless, non-shot manual game
event can return HTTP 201, yet be absent from its team-scoped possession list
and return HTTP 404 on team-scoped deletion. The follow-up now stores ownership
from authorized manual/CSV team context, scopes CRUD/aggregates consistently,
and labels owned playerless clip context without inventing players. It passes
127 focused tests. Authored migration `0023` adds nullable possession ownership
without backfilling; readiness and preflight require its column. The complete
integration checkpoint subsequently passed on December 26. Independent review
also found a SQLite migration hazard, now guarded and covered by dependent-record
tests. Current evidence and remaining live gates are recorded in
`PROGRESS_REPORT_2026-12-26.md`.

Legacy unassigned rows are not attributed from the creator or guessed home team:
a creator may belong to multiple teams and a game may have two participating
teams. Contradictory owner/player records are excluded from team views rather
than silently relabeled. Automatic film-level team plays remain a separate path.

## Unchanged live gates

The operator still needs to independently confirm the intended pilot deployment
and database, authorize the reviewed migration rollout through `0023`, and verify
the expected frontend/backend/worker releases together. Storage, email delivery,
worker access, signed playback, permissions, mobile/browser behavior and one
authorized full game need live acceptance. Independent unseen-game labels and
complete event-recall/coach-burden evaluation remain separate accuracy gates.

Passing local tests or pushing source does not certify an unassisted pilot or
reliable automatic full box scores. Coach review remains an optional correction
tool, not a substitute for missing validation.
