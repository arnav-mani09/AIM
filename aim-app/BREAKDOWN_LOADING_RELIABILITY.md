# Game breakdown initial-load recovery

The dashboard's Team games and film-library breakdown links lead to a workspace
that loads the game, roster, shots, and shot chart together. Previously, a failure
in any of those reads replaced the workspace with plain error text and no retry.
The initial loader also wrote state after its team/game scope was unmounted.

The error state now exposes **Retry game breakdown** and an accessible alert.
Retry immediately shows a loading status, hides the old error, and reruns only
the four authenticated reads for the current team/game. It does not create a
game, player, or shot, or replay a failed mutation. Repeated failures remain
retryable. The workspace opens only after all four reads succeed, so partial
results cannot expose a half-loaded editor. Existing post-save shot refresh and
signed-video-URL recovery remain separate and preserve their current drafts.

The load effect ignores success, failure, and final loading-state updates after
cleanup. Team/game-keyed remounting still isolates route scopes. Cleanup ignores
late responses; it does not cancel underlying network requests.

## Regression coverage

`node scripts/check-possession-values.cjs` transpiles and executes the actual
breakdown TSX with mocked hooks, routing, and deferred API responses. Six added
checks cover initial game failure and recovery, repeated roster/shot/chart
failures and retries, authenticated scope parameters, recovered editor usability,
no mutation replay, and no state writes from abandoned successful or failed
loads. All six added checks fail against the previous page source; all 76 checks
pass with the fix.

Run from `aim-app`:

```sh
node scripts/check-possession-values.cjs
npm run test:reliability
./node_modules/.bin/tsc --noEmit --incremental false
./node_modules/.bin/eslint 'app/dashboard/games/[gameId]/breakdown/page.tsx' scripts/check-possession-values.cjs
```

These are offline source-level checks, not browser/DOM, live-account, backend,
video-processing, or model-accuracy verification. No backend contract changes.
