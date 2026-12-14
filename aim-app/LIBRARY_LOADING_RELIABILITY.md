# Independent film and clip library loading

The dashboard previously loaded both lists with `Promise.all`. A clip-list error
discarded a successful film result, and a slow clip response kept film loading.
The inverse failure also discarded available clips. Both panels displayed the
same first error even when their individual outcomes differed.

The requests now settle independently. Each controls only its own data, error,
and loading state. They retain the shared request-version guard so team changes,
unmount, accepted imports, and newer refreshes invalidate stale settlements.
Successful empty lists remain empty, not unavailable. No API contract or polling
interval changed.

## Reproduce and verify

```sh
node aim-app/scripts/check-library-loading.cjs
before=$(mktemp)
git show 26cb700:aim-app/app/dashboard/page.tsx > "$before"
node aim-app/scripts/check-library-loading.cjs "$before"
rm "$before"
```

The actual-source effect harness passes 3/8 checks before the fix and 8/8 after.
It covers independent failures/loading, both failures, empty success, cleanup,
and newer refresh invalidation. It uses deferred in-memory promises and an
extracted TypeScript callback, not React mounting, browsers, or live APIs.

Link-import retries (14), clip playback (13), unknown points (30), and legacy
possession values (64) also pass. Application TypeScript and targeted ESLint
pass. Full backend discovery passes 504 tests with network access denied;
backend code is unchanged by this fix. None of these checks certifies production
availability, deployment compatibility, or model accuracy.
