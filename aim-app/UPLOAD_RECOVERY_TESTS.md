# Repeatable coach intake reliability checks

Run from `aim-app`, using existing installed dependencies:

```sh
npm run test:reliability
```

This command runs 22 multipart transport tests plus 130 existing actual-source
handler/component checks for library loading, link retries, clip playback,
unknown point values, and legacy possession values. It exits on the first failed
suite. It does not install packages, fetch game film, call real APIs, or upload.

`scripts/check-film-upload.cjs` transpiles and executes the actual
`lib/filmUpload.ts` module with in-memory API and XMLHttpRequest replacements.
It exercises:

- Session creation and bounded four-worker concurrency.
- Pre-start, setup, signing and in-flight cancellation boundaries.
- Valid resume, invalid session geometry, wrong file sizes, wrong saved part
  sizes and out-of-range saved parts.
- Fresh signing for part retries, bounded completion retries and non-retryable
  completion validation failures.
- Received-byte reconciliation and rejection of unrelated conflicts.
- Waiting for sibling signing to settle before returning the original failure.
- Already-received uploads, confirmed missing uploads and ambiguous cancellation
  preserving the recoverable session.

All 22 tests pass against the current production module; no production transport
code was changed for these tests. This is durable coverage for existing behavior,
not a claim of a newly fixed bug or faster uploads.

Retry timers are accelerated; the tests do not validate real elapsed idle
timeouts, browser events, live storage semantics or actual network throughput.
Synthetic file slices contain sizes, not video bytes. Same-sized wrong-file
resume detection, reload-persistent upload state, exactly-once remote work and
real coach/browser end-to-end verification remain outside their scope.

Run application TypeScript separately with
`./node_modules/.bin/tsc --noEmit --incremental false`. A production build and
live deployment checks are also separate; see `../LAUNCH_CHECKLIST.md`.
