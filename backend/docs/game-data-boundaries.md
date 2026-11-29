# Shared-game film and possession boundaries

A game can involve two teams, each with separate film and player records.
Team membership alone does not make the opponent's uploads or possession
mutations part of the requesting team's workspace.

The team game detail, list and creation responses return `primary_upload_id`
from uploads belonging to the requesting team only. The smallest upload ID is
selected deterministically when multiple owned uploads exist; no owned upload
means `null`. This does not certify that the selected film finished processing.
The playback endpoint still separately enforces upload ownership. This prevents
an opponent's earlier upload from silently disabling the coach's breakdown video.

Possession edits must start from a possession attributed to a player on the
requesting team. If `player_id` is supplied, the replacement must also belong to
that team. Missing, foreign and null replacements return `400` before changing
any fields. Omitting `player_id` preserves the existing attribution. Clearing
attribution is rejected because these player-scoped lists and charts cannot
retain visibility or ownership for an unassigned record.

Deletion now uses the same player/team boundary as listing and editing. An
opponent's or unassigned possession returns `404` without deletion. Unassigned
legacy/manual non-shot records remain outside these player-scoped mutation
routes: there is no possession-level team ownership column from which to safely
infer who may change them. This is not a historical-data repair or a new
role-based review requirement.

## Validation

```sh
cd backend
.venv/bin/python -m unittest tests.test_game_boundaries tests.test_game_matching -q
```

In-memory API regressions cover home/away film selection, no owned film, stable
multiple-upload selection, foreign/missing/null player replacements, valid
reassignment, unrelated field edits, and own/opponent/unassigned deletion.
Membership dependencies are overridden to isolate resource boundaries; these
tests do not validate authentication, PostgreSQL concurrency, live playback or
statistical recognition accuracy.
