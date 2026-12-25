# Coach report, season, and chat request recovery

## Blocker and fix

Season, scouting source lists, selected-opponent reports, and chat already had
error/retry UI and scope isolation, but an indefinitely pending network request
never reached that UI. Chat remained busy and could not accept another question.

Their API functions now share a 30-second deadline covering both response headers
and JSON bodies. Deadline expiry aborts the transport and rejects even when a
transport ignores abort. No request is automatically replayed, including chat's
POST. The coach chooses whether to retry. A timeout does not prove that the server
stopped processing the original request.

Chat retains caller cancellation on unmount and restores the failed question
unless the coach has typed something newer. Season/scouting retain keyed scopes
and live-effect guards. Existing score normalization continues to hide unavailable
or partial values rather than synthesizing scores. HTTP error details are shown
only when they are text; invalid JSON and structured validation errors get
actionable fallback messages.

## Regression evidence

Run `node scripts/check-coach-requests.cjs` from `aim-app`, or use the existing
`npm run test:reliability` chain, which includes this harness.

The existing unknown-points probe also executes the season/insights source. Its
VM now provides browser abort and timer-cleanup globals directly, without
replacing its fetch, hooks, assertions, or source modules. The probe remains
directly runnable with `node scripts/check-unknown-points.cjs`.

The harness transpiles and executes actual TypeScript API modules, the request
helper, normalization code, and scoped component functions. Controlled fetch
promises and virtual deadlines check stalled headers/bodies for all three APIs,
abort propagation, pre-cancelled chat, no automatic replay, request scope,
HTTP/JSON errors, partial/empty data, chat question restoration and newer typing,
busy submit suppression, read-view timeout alerts, explicit retries, and abandoned
report-effect suppression.

Validation for this pass: focused harness and the full `npm run test:reliability`
chain passed; `npx tsc --noEmit --incremental false` and scoped ESLint passed.
Full `npm run lint` completed with zero errors and eight existing effect-state
warnings in out-of-scope clip/film/breakdown pages. `git diff --check` passed.

## Limitations

This deterministic Node hook/JSX harness is not a React DOM or browser test.
It does not validate layout, real networking, backend cancellation, authorization
enforcement, or model answer quality. It uses existing keyed component boundaries
but does not emulate React reconciliation. Read requests are not aborted on
unmount; existing live guards suppress stale results and the deadline bounds
their lifetime. No polling or automatic refresh was added for processing films.
The fixed deadline can require a deliberate retry for particularly slow chat.
