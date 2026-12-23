# Analysis retry response recovery

The optional correction workspace uses the existing authenticated, team-scoped
`POST /teams/{team_id}/film/{upload_id}/events/rerun` contract. A synchronous ref
lock prevents repeated clicks before React renders the disabled button.

Both successful and failed POST responses trigger one authoritative events GET.
A timeout or lost response can occur after the server claims an attempt, so the
page does not automatically repeat the POST. It keeps the request error visible
and resumes polling when the GET reports pending. A failed reconciliation keeps
the last loaded events and exposes the read failure. Existing pending-state
polling continues; ready/failed states stop that poller as before. Responses after
scope unmount do not update state or start reconciliation in the abandoned scope.

Run `node scripts/check-review-recovery.cjs` or `npm run test:reliability`.
The actual-source mocked-hook regression fails on the previous implementation
because a lost POST response never starts a GET. Checks cover scope parameters,
duplicate submission, pending-to-ready polling, refresh failure and late response
cleanup. These are offline JavaScript checks, not browser, live worker, or model
accuracy verification. Backend dispatch safety and configuration restrictions are
documented in `backend/docs/analysis-recovery.md`.
