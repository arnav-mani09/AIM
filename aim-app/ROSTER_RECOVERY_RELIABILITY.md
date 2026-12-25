# Roster response-loss recovery

Run `node scripts/check-roster-recovery.cjs` from `aim-app`.

The offline harness transpiles the actual `TeamRosterPanel` function, replaces only its JSX return with observable state and handlers, and supplies synthetic React hooks, deferred API calls, and timers. It does not access the backend, environment secrets, or network.

An ambiguous mutation failure triggers exactly one read-only roster refresh, bounded to 30 seconds even if the API promise never settles. No POST or PATCH is replayed. Exact name and jersey matches confirm creates; edits additionally require the submitted player ID. Unchanged or mismatched results and failed/timed-out refreshes retain the draft and explain the uncertainty rather than claiming a duplicate or success. Refreshed jerseys still prevent duplicate creates.

Tests cover committed create/edit response loss, exact matches, unchanged/mismatched refreshes, wrong edit IDs, refresh failure and timeout, late results, draft retention, duplicate locks, released edit/cancel controls, definite rejection, and token/team-scope unmount cleanup. The keyed wrapper continues to remount independently of roster readiness. JSX/browser interaction is not simulated; actual handler and state behavior is exercised.

Integration: errors exposing `ambiguous: false` or a sub-500 HTTP `status` are treated as definite failures; `ambiguous: true`, server errors, and unclassified transport failures reconcile conservatively. The parent-owned API layer supplies bounded mutation waits; this component never retries a mutation automatically.
