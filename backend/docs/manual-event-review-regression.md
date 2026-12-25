# Manual event review regression evidence

Run `tests.test_manual_event_review` with the backend virtualenv and the existing
`tests.isolated_suite` bootstrap. The separate wrapper discovers six tests;
`_isolated_manual_event_requests` and its isolation assertion count are unchanged.
Each regression runs with sanitized environment variables, dotenv disabled,
network guards, and disposable SQLite only.

Coverage:

- Structural assertions require update/add-shot/add-play/swap routes to request
  the upload lock and both worker loading and swapping to refresh-lock the upload
  and refresh event identities.
- Synthetic stale-session checks verify that a second swap reads the committed
  event team and swap metadata, and worker loading reads the current duration and
  reviewed event rather than overwriting the coach's edit.
- Distinct swap keys toggle sequentially; replaying either returns current state
  without another toggle, including subsequent timestamp edits. Unknown `swapkey`
  fields (alone or alongside a valid key) return 422 without changing the team.
- Migration `0022` is imported and its actual `upgrade()` and `downgrade()` run
  through Alembic Operations against disposable SQLite. Minimal prerequisite
  tables intentionally isolate this migration; this is not full-chain validation.
  No ORM `create_all()` is used as migration evidence. Inspection verifies the
  composite PK, target uniqueness, and all four foreign keys. Executed writes
  verify duplicate-key/target rejection, owner/team RESTRICT, target SET NULL,
  retained tombstone key rejection, and multiple null-target ledger entries.
- PostgreSQL offline Alembic rendering checks both upgrade and downgrade DDL,
  including the composite PK, unique targets, and deletion actions.

These are sequential functional and structural checks, not runtime PostgreSQL
concurrency evidence. SQLite does not implement PostgreSQL row-lock behavior;
offline PostgreSQL DDL rendering does not execute transactions on PostgreSQL.

## Focused validation results

Validated through the sanitized, network-guarded `isolated_suite.BOOTSTRAP`:

| Suite | Passing tests |
| --- | ---: |
| `tests.test_manual_event_review` | 6 |
| `tests.test_manual_event_requests` | 10 |
| `tests.test_shot_events` | 42 |
| `tests.test_worker_event_results` | 26 |
| `tests.test_worker_processing_results` | 16 |

All 100 passed. No production regression was reproduced by these focused checks.
