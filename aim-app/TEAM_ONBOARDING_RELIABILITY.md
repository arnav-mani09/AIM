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

```sh
cd aim-app
node scripts/check-team-actions.cjs
node scripts/check-team-loading.cjs
npm run test:reliability
```

The first committed harness extracts the actual three async handlers and their
form-control attributes with the installed TypeScript parser. Its 16 cases use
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

Client locks prevent overlapping submissions in this mounted dashboard, not
server-side idempotency across tabs, reloads, lost responses or process crashes.
An ambiguous create-team response still requires checking existing workspaces
before intentionally retrying. Cancellation of stale state does not cancel an
already-sent request or undo a server write. API authorization remains decisive;
these UI controls do not grant membership or replace server permission checks.
