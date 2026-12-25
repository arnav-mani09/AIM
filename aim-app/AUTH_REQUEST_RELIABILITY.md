# Authentication stalled-request recovery

Login, registration, and email verification use `lib/authRequest.ts`, which
delegates to the existing, unchanged `lib/coachRequest.ts`. Its single 30-second
deadline covers both response headers and JSON body consumption, including error
bodies. The deadline races the request rather than relying on fetch honoring
abort. Timers and caller abort listeners are cleaned up when the request settles.

A timeout is not proof of server failure: registration may have created an
account, or verification may have consumed the one-use token, before the response
was lost. Feedback tells coaches to check their inbox or try signing in before
deliberately trying again. No request is automatically retried. Login and
registration release their duplicate-submission locks after a timeout, retain
field values, and permit a deliberate resubmission. Successful submissions stay
locked until navigation. Existing unmount/identity guards prevent late writes
and redirects.

Verification retains both successful and failed promises for each token for the
mounted page's lifetime. Effect replay and navigating away from and back to a
token therefore do not resend it. An error offers a sign-in link instead of a
verification retry. Verification requests are allowed to finish within the
deadline after effect cleanup so effect replay can reuse the same request;
cleanup still suppresses stale UI changes and redirects. A full reload or a new
mount can send the token again; there is no cross-session deduplication guarantee.

## Evidence and limits

Run from `aim-app`:

```sh
node scripts/check-auth-submissions.cjs
node scripts/check-email-verification.cjs
npm run test:reliability
npx tsc --noEmit
npx eslint app/auth lib/authRequest.ts scripts/auth-vm.cjs scripts/check-auth-submissions.cjs scripts/check-email-verification.cjs
```

The auth harnesses transpile actual TSX and actual request helpers into VMs with
mocked hooks, fetch, and timers. They exercise stalled headers, successful bodies,
and error bodies even when mocks ignore abort; check explicit recovery, late
response suppression, no automatic replay, and retain existing duplicate-lock,
unmount, token-change, credential-validation, and redirect assertions. Synthetic
timers verify settlement logic, not real elapsed time. These are not browser,
backend, email-delivery, storage-policy, or deployed-service tests. No live
authentication calls are required or made by these harnesses.
