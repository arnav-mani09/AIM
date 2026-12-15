# Email verification lifecycle reliability

The backend consumes a verification token once, then clears it. The old page
issued a new POST on each effect setup, so effect replay could consume the same
token twice. It also applied late outcomes to a different query token and left
redirect timers running after navigation or unmount.

The page now keeps a mount-local promise per token. Effect replay subscribes to
the same pending request rather than repeating its mutation. Successful results
can be reused during the same mount; failures are removed from that cache.
Effect consumers independently ignore stale settlements and clear their redirect
timer on cleanup. Visible status is scoped to the current query token, so a new
pending token cannot display an old success. Error bodies are normalized to a
readable fallback when they are structured or not JSON; status messages use
accessible status/alert roles.

The request is intentionally not aborted on effect cleanup: aborting a response
does not undo server-side consumption of a one-use token. This is not server
idempotency, cross-tab deduplication, or recovery after a full reload consumes
an already-used token. The cache is memory-only for this mounted page and does
not log or persist verification tokens. No backend auth policy changed.

```sh
cd aim-app
node scripts/check-email-verification.cjs
npm run test:reliability
./node_modules/.bin/tsc --noEmit --incremental false
./node_modules/.bin/eslint --plugin react-hooks app/auth/verify/page.tsx
```

The actual-source harness simulates hooks/effect cleanup and fetch settlements:
the previous page passed 3/12 checks; the fixed page passes 12/12. The full
reliability command passes 22 multipart tests and 145 other checks. TypeScript
and targeted verification-page lint pass. Runs were network-denied; no real
email, token, browser/DOM, backend mutation or account creation was used. Hook
simulation covers concrete lifecycle contracts, not full browser integration.
