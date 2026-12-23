# Game list read/create reliability

## Reproduced blocker

The dashboard starts its games read as soon as a team is selected. The create
form remains usable while that read is pending. If a coach creates a game and
the successful write finishes before an older list snapshot, the old read used
to replace the list outright. The newly saved game and its shot-breakdown link
disappeared, despite the form clearing successfully. Reloading or changing teams
could recover the server record, but retrying creation could create a duplicate.

The games effect clears the list only when the team/token scope changes. A
dedicated **Retry games** button repeats only the list read, preserving loaded
games and successful local creates while loading or after another read failure.
Read snapshots merge behind existing entries, deduplicating by ID and preserving
local create responses. Effect cleanup cancels obsolete response handling,
including older retries; it does not abort the underlying network request.
Create success also upserts by ID, placing the canonical POST response first.
If a games GET sees the committed record before its POST response arrives, that
snapshot record is replaced rather than duplicated.

Read errors render independently of the list, so saved games and breakdown links
remain accessible. Create errors render beside the form and use separate state:
a successful read cannot clear a write error, and a write cannot clear a read
error. Same-scope retries do not reset create status or release its submission
lock. Team/token changes reset scoped list/error/status state and abandon old
responses.

Successful creates clear only the exact submitted form object. Each existing
editable field creates a new draft object on change, so edits made while a save
is in flight remain intact when that earlier save resolves.

## Verification

`node scripts/check-game-list-races.cjs` extracts the actual dashboard effect,
create callback, retry callback, games-list JSX and create-form JSX using the
installed TypeScript parser, then runs deferred API promises and lightweight JSX
evaluation. The new regression first failed against the previous implementation
because no dedicated retry action existed. The additional snapshot-before-POST
regression failed with IDs `[22, 11, 22]` before the create upsert. Sixteen
regression groups cover:

- Write-before-read, duplicate IDs with an older snapshot, and read-before-write.
- A read that includes the committed game before its POST response, without
  duplicate IDs and with the canonical POST record preserved.
- Read failures after successful writes and late success/failure after cleanup.
- Abandoned create/read scopes, retry request team/token scope, and latest read
  ordering for both stale successes and stale errors.
- Loaded-list/link visibility during retry and after failure; retry invokes no
  creates and is wired to the read effect dependency.
- Independent read/write errors, write-error visibility after successful reads,
  and saved-link visibility despite read failures.
- Actual input changes to each editable field during a save, unchanged-draft
  clearing, and submission locks/status surviving list retries.

The harness is included in `npm run test:reliability`. It uses mocked callbacks,
not a browser, real account, network request, or backend integration.

Local validation passed: `npm run test:reliability`, `npx tsc --noEmit`,
`npx eslint app/dashboard/page.tsx scripts/check-game-list-races.cjs`, and
`git diff --check`.

## Remaining gaps

- Lost create responses are ambiguous: client submission locks are not server
  idempotency across reloads or tabs. Check existing games before retrying.
- Merge behavior favors already-visible game records; retry is recovery from
  missing/failed reads, not reconciliation of external edits or deletions.
- Authorization, real upload processing, persisted game visibility and live
  shot-breakdown behavior were not verified against remote services.
