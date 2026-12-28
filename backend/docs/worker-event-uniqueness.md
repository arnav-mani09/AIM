# Unique worker events before publication

## Reproduction

On December 28, 2026, a synthetic completed worker result containing the same
made field goal twice passed collection and stored two shot rows. Duplicate
rebound rows were also accepted. This bypassed the exact-identity rejection
already enforced by `worker/shot_events._validate_events`; backend publication
previously relied on the current worker implementation enforcing that contract.
No real-film duplication or accuracy change is claimed.

## Contract

`WorkerEventsPayload` now rejects repeated `(type, timestamp, team)` identities
after validating each event, matching the worker's existing contract. Defaults
are considered, so a legacy implicit shot and an explicit `type: shot` cannot
bypass the check. Conflicting outcomes at the same identity are rejected rather
than selected, merged or summed. No fuzzy time matching is added.

Different event types, opposing teams and distinct exact timestamps remain
valid even when the events are close together. In particular, a shot, turnover
and rebound can share a timestamp. This does not deduplicate events across
reruns or uploads; existing replacement/review retention rules still apply.

The collector follows its existing invalid-result path: terminal recoverable
error, cleared job ID, and preserved prior events, metadata and artifact URL.
The direct loader rejects before deleting or adding any events. No historic
rows, model artifacts, thresholds, migrations or worker code are changed.

## Verification

Five synthetic regressions produced four failures before the schema fix; the
coincident-distinct-events control passed. All 97 focused worker-result,
shot-event and point-provenance tests pass afterward using in-memory/temporary
SQLite, mocked Modal, dotenv bypass and OS network denial. Full offline checks:

```sh
python3 tools/check_coach_demo.py
```

The complete offline checkpoint passes all four checks: 741 backend tests,
frontend reliability, frontend TypeScript and 883 ML/worker tests.

This is publication integrity, not a measured detector/classifier improvement
or a guarantee of live PostgreSQL/worker deployment compatibility.

Read-only checks of the existing `.v4.split.json` caches found no repeated
persisted shot identities in 120 Mitty and 142 Riordan FG/FT rows. Both files
retained their byte hashes:

| Input | SHA-256 |
| --- | --- |
| Mitty split | `08d3679a50b225ec9cfcdc7ca0bf26403fcb4cc43ef28323db6540019a6dd328` |
| Riordan split | `5a06091fc45ee09dc836939f1b44bec51c794f7dc4bf3022744b705ef8c22684` |

This is a compatibility census of cached shot identities, not fresh extraction,
possession validation, full publication replay or basketball ground truth.
