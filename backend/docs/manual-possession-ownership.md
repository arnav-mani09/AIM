# Team ownership for manual game events

New manual and CSV possessions store `team_id` from the authenticated,
team-scoped URL/import context. Clients cannot override or PATCH this ownership.
`PossessionRead.team_id` exposes it as an optional field; historical rows may
remain null. Membership and game participation checks still run before writes.

This fixes accepted playerless, non-shot manual events disappearing from team
lists and returning 404 on edit/delete. A creator may belong to both teams in
the same game: creator identity and the home side are not ownership substitutes.

## Read and correction policy

- Playerless events with explicit ownership appear only in their team's game
  list, edits, deletion and confirmed recorded-event counts. They do not invent
  player identities, player insights or automatic basketball statistics.
- Legacy assigned events with null ownership keep their existing player-based
  team scope. Legacy playerless rows remain unattributed and are not assigned
  to a team by this migration or by a read.
- Explicit ownership that contradicts a player's current team is hidden from
  team CRUD/aggregate/chart queries rather than relabeled as the other team.
- Turning a playerless event into a shot requires an authorized same-team
  shooter and the existing shot fields. A failed conversion changes nothing.
- Explicitly removing a player from a non-shot event preserves team ownership
  and visibility. For a legacy assigned event, this authorized correction records
  the team before removing the player; ordinary reads still do not backfill it.
  Shots cannot lose their shooter, and rejected corrections change no fields.
- Clip context may show both participating teams' game events as before, but
  now labels explicitly owned playerless events by team without adding a player.
  Legacy unassigned and contradictory ownership stay unlabeled.
- Keyed creation identities remain actor/team/game scoped. Retries preserve
  the original event; deleted targets remain tombstones. This is not an
  exactly-once PostgreSQL concurrency claim.

## Authored migration and rollout

Revision `0023`, following `0022`, adds nullable integer `possession.team_id`
and named foreign key `fk_possession_team_id_team` to `team.id`. There is no
backfill, guessed team, default team or historical rewrite. It is authored and
tested locally, not applied to any configured or production database.

An authorized operator must confirm the target, review lock/table-size costs
and backups, and apply the chain through `0023` before this backend serves
traffic. Readiness resolves all mapped possession columns in the same zero-row
query, and offline preflight requires the ownership migration. Neither verifies
live constraints, indexes, migration history or runtime concurrency.

Drain incompatible old writers for playerless manual logging: older writers do
not set ownership and older readers cannot show newly owned playerless rows.
A backend rollback should retain the additive column and data. Downgrading
`0023` drops ownership attribution; do not discard that information while any
owned events or retrying clients depend on it. Resolve rollback/data-retention
plans through the reviewed operational procedure, not a blind downgrade.

## Offline evidence

```sh
cd backend
.venv/bin/python -m unittest tests.test_manual_possession_ownership tests.test_possession_team_migration tests.test_readiness tests.test_film_import_preflight
```

Tests cover same-creator/two-team isolation, CRUD, confirmed counts, rejected
events, shot conversion, legacy rows, contradictory ownership, clip labels,
client spoofing, outsider denial, keyed replays/tombstones, missing readiness
columns and missing migration prerequisites. Synthetic SQLite migration
roundtrips preserve legacy rows and check the new FK; PostgreSQL DDL is rendered
offline. These do not exercise a live full-schema migration, PostgreSQL locks,
private film or real playback.

SQLite batch recreation with foreign-key enforcement enabled can cascade-delete
clip links and null manual-event replay targets when Alembic replaces the parent
table. Revision `0023` rejects this mode before any schema changes, on upgrade
and downgrade. Isolated SQLite migration fixtures disable enforcement before the
transaction, preserve both incoming reference types, check `PRAGMA foreign_key_check`
and verify that restoring enforcement rejects invalid owners. This is not a
recommendation to disable integrity checks on a live database; the deployment
procedure remains PostgreSQL-only and requires an authorized operator.
