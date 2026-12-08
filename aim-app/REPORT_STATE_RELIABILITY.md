# Season and scouting report reliability

## Demonstrated failures

Both views previously retained loaded data and errors when their token or team
props changed. Dashboard keys covered team changes, but not token changes; the
components themselves were unsafe when reused without those parent keys.
Effect cleanup prevented late requests from writing, but did not remove already
rendered results. A scouting request failure also remained visible while a
different game selection was loading. Neither initial load offered retry.

## Changes

- A token/team-keyed inner view starts with empty state before displaying a new
  scope. Returning to a prior scope creates a fresh instance, not a cached report.
- Initial season/scouting failures offer an accessible retry. Retry remounts the
  failed load; it does not require reloading the browser or uploading film again.
- Opponent requests live in a selection-keyed component. A changed selection
  cannot display another selection's report or error.
- Report retries preserve selected games. Results are tagged with the attempt
  that requested them, so an old error is hidden while retry is pending.
- Existing effect cleanup rejects abandoned responses. Team cards, coverage,
  shot totals, navigation, and optional correction behavior are unchanged.

## Local verification

The no-network, TypeScript-transpiled component probe is saved locally at
`/tmp/aim-view-reliability.cjs`. It implements explicit hook state, effect
cleanup, and keyed component unmounting, with deferred API responses. It is
not a browser/DOM test or an added application test framework.

```sh
BASELINE=1 node /tmp/aim-view-reliability.cjs
node /tmp/aim-view-reliability.cjs
aim-app/node_modules/.bin/tsc --noEmit --incremental false --project aim-app/tsconfig.json
cd aim-app && ./node_modules/.bin/eslint components/SeasonView.tsx components/ScoutingView.tsx
```

The baseline loads source from commit `ec4082e`, without reverting working files.
Of twelve assertions, ten fail before the fix and all twelve pass afterward:

- Each view hides previously loaded data immediately on team or token changes.
- Each view offers retry after initial failure and recovers with a new response.
- Each view ignores an abandoned scope's late failure (passing baseline controls).
- Each view hides an old load error when the token changes.
- A new scouting selection clears the prior selection's error before resolution.
- Scouting retry preserves checkboxes, and an abandoned retry cannot replace the
  current selection's successful report.

The harness/logs are local verification artifacts, not shipped runtime code.
There is no API change, inference, real-film processing, browser verification,
new coach-review requirement, or model-accuracy claim. Requests already sent to
the server are not cancelled; their stale results are ignored on the client.
