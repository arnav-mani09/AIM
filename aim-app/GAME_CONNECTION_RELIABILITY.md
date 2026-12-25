# Connected games: local checks

Run from `aim-app` without network or backend:

```sh
node scripts/check-game-selection.cjs
node scripts/check-game-request-waits.cjs
node scripts/check-game-list-races.cjs
node --test scripts/check-film-upload.cjs
node scripts/check-team-request-waits.cjs
npx tsc --noEmit
```

Both intake methods offer an optional explicit game, scoped to the current team
and authentication scope. Labels include dates and IDs; identical matchups stay
separate. No game is selected automatically. Missing selections use existing
backend matching (null), not the first result. Paused direct uploads retain their
original game ID when resumed. Games-list failures leave optional upload usable.

Game creation reuses its UUID after an ambiguous failure only while the draft
and scope remain unchanged. Edits, success, team or token changes retire it.
The 30-second request bound includes response-body reading; no POST is replayed
automatically. Durable deduplication requires the backend UUID implementation.

Coach/admin library recovery links unassociated existing film through
`PATCH /api/v1/teams/{team_id}/film/{upload_id}/game` with `{game_id}`. PATCH is
bounded, never automatically replayed. Failure triggers one bounded GET to
reconcile the row, retaining other film rows and pending upload state. Backend
authorization remains authoritative. UI deliberately does not expose unlink or
reassignment of already-associated records, or uploader-only permissions.

These are local source regressions, not browser or live storage/API validation.
The PATCH endpoint must be deployed with this frontend. Link import also requires
backend `FilmImportStart.game_id` support, now implemented locally; older backends
may ignore that field. This is not a deployed compatibility check.
