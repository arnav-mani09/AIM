# Explicit film game recovery

`PATCH /api/v1/teams/{team_id}/film/{upload_id}/game` accepts a required
`{"game_id": 123}` or `{"game_id": null}` JSON body. Unknown fields, omitted
`game_id`, booleans, strings, and fractional IDs are rejected with 422.
Null explicitly unlinks; an integer links or replaces the current association.
Repeated requests are safe and return 200 with the existing `GameUploadRead`,
including `game_id`, `game_matchup`, and `game_scheduled_at` (all null when unlinked).

Authentication and membership in the path team are required. Only memberships
with the explicit `coach` or `admin` role may edit associations. Being the
uploader or team creator alone does not grant this permission. Other members
receive 403 before upload/game lookup. Missing and foreign-team uploads share
`404 Upload not found`; missing, foreign, and teamless games share
`404 Game not found`. Either home or away participation authorizes a game.

Selection is by ID, never inferred from title, matchup text, or date. This allows
recovery where repeated matchups on different dates make automatic matching
ambiguous. Unlink does not trigger automatic matching. The upload row is locked
for mutation; only its game association changes. Upload/processing timestamps,
status, worker jobs, shots, other events, and segments remain unchanged. No
storage calls, processing refresh, migration, or worker dispatch is performed.
Concurrent game/team edits are not serialized by this upload-row lock.

Local regression check (in-memory SQLite only, network blocked):

```sh
PYTHONPATH=backend backend/.venv/bin/python -m unittest discover -s backend/tests -p test_film_game_recovery.py
```
