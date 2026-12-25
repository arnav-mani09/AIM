# Team onboarding reliability

## Demonstrated failures and changes

- Two calls to the same create-team callback before React rerendered sent two
  API requests. Create, join and invite actions now acquire independent synchronous
  ref locks before awaiting their API calls. Each releases its lock after success
  or failure, and late results/errors do not change state after unmount.
- Form fields and submit controls disable while their own action is pending, so
  successful saves cannot silently clear a newer draft. Failed requests preserve
  entries and allow a deliberate retry. Different forms remain independent.
- Join errors are announced as errors rather than green success text. Invite
  failures appear within the invite form, not the separate join form. Selecting
  a different invite team clears the previous team's code and error message.
- The original team-read effect depended on the film selector and captured an
  empty initial selection. A delayed response could overwrite a coach's newer
  selection. Authentication and membership reads now have separate effects;
  selection uses the latest state and film changes do not refetch membership.
- Membership reads cancel their state continuations on refresh/unmount.
  Successful create/join actions refresh the authoritative list and invalidate
  older reads, rather than allowing an older snapshot to permanently replace a
  newly received membership.

## Reproduction and verification

Create/join now have one 30-second deadline covering headers and JSON bodies,
including error bodies, even when fetch ignores abort. Timeout is ambiguous: the
message asks the coach to refresh teams before deliberately retrying unchanged
entries. No POST is automatically replayed and the caller's `client_request_id`
is never changed. Backend migration 0019 reconciles create retries with that same
identity; join retries use existing-membership behavior. Settled HTTP failures
retain `TeamApiError` status, including malformed/null/primitive error bodies.
The shared deadline primitive retains upload-specific cancellation/timeout text;
other team endpoints and dashboard handlers are unchanged by this deadline fix.

Run `node scripts/check-team-request-waits.cjs` for actual-source, offline VM
regressions with manually expired timers and stalled header/success/error bodies.
This focused harness is also wired into the package reliability script.

```sh
cd aim-app
node scripts/check-team-actions.cjs
node scripts/check-team-loading.cjs
npm run test:reliability
```

The first committed harness extracts the actual three async handlers and their
form-control attributes with the installed TypeScript parser. Its 45 cases use
deferred mocked APIs and synthetic state setters. The original callback sends
two create requests in its first duplicate-submission regression; the fix sends
one. Tests also check retry, unmount success/failure isolation, refresh requests,
field locks, and independent error messages.

The second harness extracts the actual membership-read effect. Six groups cover
preserved selection, stale success/error isolation, unmount cleanup, initial team
selection and refresh dependencies. The original source reproduces a late
selection reset from team 7 to team 1; the revised effect preserves team 7.

TypeScript, targeted dashboard lint, the full frontend reliability suite and the
network-denied production build pass. These are actual-source mocked-callback
contracts and static JSX checks, not a browser/DOM or live-account smoke test.
Existing upload recovery, game data scopes and stat contracts remain unchanged.

## Limits

Invite generation also has a 30-second header/body deadline. Its timeout does
not confirm a code or revoke an unused code that the server may have created.
There is no automatic POST replay or same-code retry guarantee. Join, create and
invite handlers compare the stored token before dispatch and before publishing
results/errors; removing or replacing it suppresses stale completions before
navigation unmount. Focused tests cover both success and failure after sign-out
or replacement, and stale-handler invocation. This does not cancel server writes
or constitute a mounted-browser authentication test.

Create-team sends an optional UUID `client_request_id` with the payload. The
mounted dashboard retains it after ambiguous failures for deliberate retries;
confirmed success, a changed draft, or a changed authentication token retires it.
The backend contract scopes persisted deduplication to the creator and rejects
reuse with a conflicting payload. No POST is automatically replayed: failures
still trigger only the existing read-only membership refresh. Late create
responses from a previous token cannot update the current account, and a late
success does not clear a newer draft.

The identity is in React memory only, matching the existing dashboard intent
pattern; it is not stored in session storage. Remounts, reloads, other tabs and
process crashes lose it. Check existing workspaces before retrying after those
boundaries; do not assume cross-reload deduplication. Client locks prevent
overlapping submissions only in this mounted dashboard.
Cancellation of stale state does not cancel an
already-sent request or undo a server write. API authorization remains decisive;
these UI controls do not grant membership or replace server permission checks.

The actual-handler harness additionally checks UUID format, same-key ambiguous
retry, rotation after confirmed success (including an identical next payload),
each changed payload field, newer-draft preservation and stale token success/error
isolation, including switching away and back. This is mocked local verification,
not proof of backend persistence or a live-browser test.

The latest scope/draft guard updates in a layout effect at commit rather than a
passive effect. Two extra cases defer passive effects and settle the prior
account's success/failure after the next token commits; stale results remain
ignored. Reverting that guard to a passive effect fails the regression. The
harness explicitly simulates the commit/effect ordering; it is not a mounted
React scheduling test.

The create submission lock is owned by its account scope. Two further cases leave
the old account's request unresolved, start a new-account submission, then settle
the old success/failure while the new one remains pending. Old cleanup neither
blocks the new account nor releases its duplicate-submit lock.
