# Clip loading and playback recovery

Clip metadata now uses a 30-second transport deadline covering response headers
and success/error bodies. A stall becomes a readable error with the existing
Retry clip action instead of leaving Loading clip indefinitely. Reads use
`cache: "no-store"`, preserve typed HTTP errors, and never automatically retry.
Existing mounted-scope guards ignore late metadata after team/clip navigation.

The clip player remembers finite, nonnegative positions before media failure
and during playback. Explicit Retry video obtains a replacement signed URL and
restores the saved position, clamped to both source-clip bounds and any finite
replacement duration. A later loaded-data event keeps the latest position rather
than resetting to the clip start. Invalid error-time readings retain the last
known position. Media ending at/before the clip start or rejecting the deferred
seek exposes the existing retry state; deferred seeks cannot mutate a removed
player. Playback still pauses at the clip end and native Play replays a completed
clip from its start.

Recovery does not automatically play, reload metadata, republish a clip or
rewrite its source range. Position is local to the mounted team/clip workspace,
not a cross-reload or cross-device resume guarantee. Switching team/clip creates
a new workspace and clears its playback state.

## Recorded context and corrections

The context panel labels linked rows as recorded events, not ball touches or
full-game statistics. A pending row with the optional `review_status` field is
shown as Unreviewed; older responses without that field remain readable without
an invented status. Review remains optional. The backend excludes explicitly
rejected manual/CSV events from current context and counts; reconfirmed events
return on refresh. Metadata refresh is still required to see changes elsewhere.

The existing `touches` and `total_possessions` API fields remain backward-compatible.
No player, game, playback or retry state changes are introduced by the label
update. The actual-source clip harness now passes 25 checks, including pending,
confirmed and legacy context controls. Targeted lint has zero errors and the
existing state-in-effect warning.

## Offline verification

```sh
cd aim-app
npm run test:clip-recovery
```

The seven transport checks execute the actual API source against fake timers
and fetch. The 23 page checks execute actual TSX with mocked hooks, requests and
media. They cover deadlines, typed errors, scope navigation, metadata retries,
position restoration, replacement duration, invalid positions, rejected seeks,
deferred callbacks and clip-end behavior. Both are included in
`npm run test:reliability`. These checks do not exercise browser media decoding,
real signed URLs or real network playback.
