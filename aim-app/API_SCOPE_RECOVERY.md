# Scoped review mocks and possession confirmations

Review mock selection and successful-real-read tracking use the exact
`(token, teamId, uploadId)` tuple. All review reads and writes pass that scope.
Development initial-read fallback applies only before that scope has loaded real
data. Real write failures never enable mock mode or replay a mutation.

Required parent page contract (page deliberately not edited here): replace
`forceMock()` with `forceMock(token, teamId, uploadId)` when `mock=1`, before
loading that scope, and replace `isUsingMock()` with
`isUsingMock(token, teamId, uploadId)` for mock indicators. No-argument calls
remain TypeScript-compatible but are inert (`forceMock`) or false
(`isUsingMock`); they cannot select an unrelated scope. Production forceMock
remains disabled. Returning to the same tuple retains its mock selection.
Mock fixture contents remain the existing shared development fixture; this
change isolates routing/selection, not independent fixture datasets.

Possession create/update network errors and unreadable success confirmations
instruct coaches that the write may have succeeded and to refresh and inspect
before deliberately retrying. HTTP errors retain TeamApiError and their status.
Existing deadlines and no-automatic-replay behavior are unchanged.

Offline actual-source checks:
`node scripts/check-review-mutations.cjs`,
`node scripts/check-coach-mutation-waits.cjs`,
`node scripts/check-team-request-waits.cjs`, and
`./node_modules/.bin/tsc --noEmit --incremental false`.
