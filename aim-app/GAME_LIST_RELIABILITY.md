# Game list read/create race

## Reproduced blocker

The dashboard starts its games read as soon as a team is selected. The create
form remains usable while that read is pending. If a coach creates a game and
the successful write finishes before an older list snapshot, the old read used
to replace the list outright. The newly saved game and its shot-breakdown link
disappeared, despite the form clearing successfully. Reloading or changing teams
could recover the server record, but retrying creation could create a duplicate.

The games effect clears the list at the start of each scope's read. Any entries
present when that read completes are therefore successful local creates during
the pending read. The read now merges its snapshot behind those entries,
deduplicating by ID and preserving the newer local create response. Existing
effect cleanup and create scope checks still isolate team/token changes.

## Verification

`node scripts/check-game-list-races.cjs` extracts the actual dashboard effect and
create callback using the installed TypeScript parser and runs deferred API
promises. Before the fix, the first regression fails with IDs `[11]` instead of
`[22, 11]`. Afterward, seven groups cover write-before-read, duplicate IDs with
an older snapshot, read-before-write, failed reads after successful writes,
late read success/failure after cleanup, and team/token scope abandonment.

The harness is included in `npm run test:reliability`. It uses mocked callbacks,
not a browser, real account, network request, or backend integration.

## Remaining gaps

- A failed games read still has no dedicated retry control; reselecting a team
  or reloading is required. Create and list errors also share one message state.
- Lost create responses are ambiguous: client submission locks are not server
  idempotency across reloads or tabs. Check existing games before retrying.
- In-flight game fields remain editable; a successful response can clear a newer
  draft. This change preserves saved game access, not unsaved form drafts.
- Authorization, real upload processing, persisted game visibility and live
  shot-breakdown behavior were not verified against remote services.
