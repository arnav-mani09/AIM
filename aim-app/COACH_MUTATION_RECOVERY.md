# Roster, segment and clip request recovery

Roster reads/writes, film-segment reads/writes, segment publication and the scoped
clip list now use 30-second deadlines covering headers and JSON/error bodies.
Clip DELETE also has a deadline and accepts empty successful bodies. Settled
HTTP failures retain `TeamApiError.status`, including null/malformed error JSON.
No mutation is automatically replayed. Timeout does not prove the server stopped
or rolled back the request.

Segment creation accepts an optional `client_request_id` in its payload;
`publishFilmSegment` accepts an optional fifth UUID argument, sent in a JSON body.
Legacy publication calls still send no body. Durable replay protection requires
the compatible backend and its reviewed migration; client deadlines alone do not
provide it. Editor identities and reload limits are in `SEGMENT_INTENT_RECOVERY.md`.
Roster reconciliation and exact-match limitations are in `ROSTER_RECOVERY_RELIABILITY.md`.

If a clip deletion fails or times out, the dashboard performs one bounded,
read-only scoped list request. Confirmed absence removes only that clip's local
row, preserving unrelated rows. Presence keeps the original error; failed
reconciliation explains uncertainty and asks for refresh. It never repeats DELETE
automatically. Team/account guards prevent stale feedback, list changes and lock
cleanup from crossing scopes. This does not change backend deletion authorization
or make a second backend DELETE return success.

Run from the repository root:

```sh
node aim-app/scripts/check-coach-mutation-waits.cjs
node aim-app/scripts/check-clip-deletion-recovery.cjs
node aim-app/scripts/check-roster-recovery.cjs
node aim-app/scripts/check-segment-intents.cjs
```

The 59 transport checks execute actual API source with mocked timers/fetch.
Deletion checks execute the actual handler with deferred mocked writes/reads,
including lost success, confirmed absence, failed refresh and scope-owned locks.
They do not mount React or validate live storage, browser abort behavior,
production authorization, PostgreSQL concurrency or deployed migrations.
