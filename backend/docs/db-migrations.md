# Database setup & migrations

## Current authored head: 0023 possession team ownership

Revision `0023` follows `0022` and adds nullable `possession.team_id` plus its
named foreign key to `team.id`, without backfilling or guessing legacy ownership.
New manual/CSV writes set ownership from the authorized team context. See
`manual-possession-ownership.md` for scoped reads, legacy compatibility, tests
and rollback/data-retention rules. This migration is authored only, not applied
live. Confirm the target and review/apply the chain through `0023` before serving
this backend; `/ready` now resolves mapped possession columns as well. It still
does not certify constraints, indexes, migration history or concurrency.

## Authored release: 0022 manual event requests

Revision `0022` follows `0021` and adds `manual_event_request` for atomic,
actor/team/resource/operation-scoped manual possession and review shot/play
additions, and replay-safe team swaps. Exact columns and legacy compatibility are
in `manual-event-idempotency.md`. The migration is authored, not applied live;
SQLite tests do not establish PostgreSQL runtime concurrency. Review/apply the
chain through `0022` before enabling these keyed clients. Preflight requires the
ledger columns; `/ready` now resolves their mapped columns in its zero-row query,
but does not certify constraints, indexes or replay/concurrency semantics. Retain request history
when rolling back and prevent outstanding keyed retries against older backends.

## Authored release: 0021 segment requests

Revision `0021` follows `0020` and adds `film_segment_request` for atomic,
actor/team/upload/operation-scoped segment-save and clip-publication retries.
Exact columns, legacy compatibility, tombstones and replay rules are in
`film-segment-request-recovery.md`. This additive migration is authored only;
synthetic SQLite upgrade/downgrade tests are not a live migration or PostgreSQL
runtime validation. An authorized operator must review/apply the chain through
`0021` before deploying the keyed segment/publication backend and frontend.

Local preflight requires its migration columns. `/ready` also resolves mapped
ledger columns, but does not certify constraints, indexes or replay behavior.
Retain the table/history during a backend rollback; older
backends do not enforce replay identity. Disable keyed retries before rollback
and do not discard history while clients can retry outstanding UUIDs.

## Authored release: 0020 game creation requests

Revision `0020` follows `0019` and adds the actor/team-scoped
`game_creation_request` ledger. Its exact schema, replay behavior and synthetic
test boundaries are documented in `game-creation-idempotency.md`. No live
migration has been run. An authorized operator must review and apply the chain
through `0020` before enabling keyed game creation in the compatible backend
and frontend. PostgreSQL runtime contention has not been exercised locally.

Local preflight requires both creation ledgers' migration columns. `/ready`
also resolves mapped ledger columns, but not their constraints, indexes or
concurrency behavior. A backend rollback
may leave the additive ledger in place, but an older backend cannot guarantee
replay protection; disable keyed retries before rollback. Do not drop the
ledger while clients can retry outstanding keys: that destroys replay history.

## Authored release: 0019 team creation requests

Revision `0019` follows `0018` and adds only `team_creation_request`:

- Composite primary key: `created_by_id` (integer FK to `user.id`, `RESTRICT`)
  and `client_request_id` (canonical UUID string, varchar 36).
- Required `fingerprint` (varchar 64) stores SHA-256 of the canonical creation
  payload, excluding the request ID.
- Nullable, unique `membership_id` references `team_membership.id` with
  `ON DELETE SET NULL`. Retained records prevent a deleted membership from
  accidentally recreating a team on retry.

This migration is authored locally, not applied or deployed. The regression
suite exercises its operations only on synthetic SQLite and renders PostgreSQL
DDL without opening a PostgreSQL connection. No existing teams need backfill;
legacy requests without a key keep their existing behavior.

Release order: an authorized operator must review/apply `0019` before deploying
the keyed creation backend and then enabling frontend request IDs. Running this
backend against `0018` alone does not support keyed creation. Existing clients
remain compatible with the new schema/backend. A backend rollback can leave the
additive table intact, but the older backend does not provide replay protection;
disable keyed retries before rollback. Dropping `0019` destroys replay history
and must not be done while clients can retry previously issued keys.

The film preflight's revision allowlist must separately recognize the `0019`
graph before release. `/ready`'s `film_database` result now resolves this ledger's
mapped columns, but does not inspect the migration marker, constraints or indexes
and does not certify the full release schema. Do not interpret readiness as proof
that the reviewed `0019` migration was applied; verify the actual target and
migration history through the authorized procedure.

1. **Create Postgres database**
   ```bash
   createdb aim
   ```

2. **Configure `.env`**
   ```env
   DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/aim
   ```

3. **Run migrations**
   ```bash
   cd backend
   alembic upgrade head
   ```

4. **Generate new migrations**
   ```bash
   alembic revision -m "add new table"
   alembic upgrade head
   ```
