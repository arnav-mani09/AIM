# Coach sign-in and registration reliability

Both forms previously relied on a rendered disabled button rather than a
synchronous request guard. Same-turn submissions issued duplicate mutations;
success re-enabled the button during its delayed redirect. Pending responses
could still write sign-in credentials or schedule navigation after unmount,
and successful redirect timers survived navigation away. Sign-in also accepted
non-string token payloads as credentials.

Each form now has a synchronous submission lock, one current abort controller,
and cleanup for its redirect timer. Late settlements must still belong to the
mounted form/current request before publishing state or credentials. Requests
are aborted on unmount, but stale-result guards remain in place because an
aborted operation can already have settled or reached the server. Success stays
locked through redirect; failure unlocks the preserved draft for explicit retry.
Pending/successful fields are disabled, autocomplete hints distinguish current
and new passwords, and feedback uses accessible status/alert roles. Error-body
fallbacks avoid rendering structured validation objects as `[object Object]`.
Sign-in requires a nonblank string token before its existing local-storage write.

```sh
cd aim-app
node scripts/check-auth-submissions.cjs
npm run test:reliability
./node_modules/.bin/tsc --noEmit --incremental false
./node_modules/.bin/eslint --plugin react-hooks app/auth/login/page.tsx app/auth/register/page.tsx
```

The actual-source mocked-hook/fetch harness passes 17/17 checks, versus 4/17
against the previous pages. The full suite passes 22 multipart tests and 162
other checks. TypeScript and targeted auth-page lint pass. All execution was
network-denied with synthetic credentials: no live registration, login, email,
browser/DOM, or authentication provider was contacted.

These client guards are not server idempotency, token cryptographic validation,
cross-tab locking, or rollback of a registration already committed by the server.
Authentication policy and token storage architecture are unchanged. A cancelled
registration may still have created an account; the existing sign-in flow remains
the recovery path. Normal successful destinations and redirect delays are retained.
