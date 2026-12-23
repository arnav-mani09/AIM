# Explicit analysis recovery

Use `POST /api/v1/teams/{team_id}/film/{upload_id}/events/rerun` with the
existing authenticated team-member session. No request body is required.

- With completed detection and usable stored tracks, this dispatches only
  `make_events` (the existing event rerun behavior).
- With detection absent, pending, or failed, this dispatches `detect_players`.
  Successful detection collection hands off to event drafting as usual.
  This also supports playable fallback films that never started detection.
- Analysis must be enabled by the server's `detection_enabled` configuration.
  The endpoint never enables it, probes configuration, or runs inference locally.
- The film must be `ready`, have a source in the configured R2 bucket, and have
  completed multipart/link intake and proxy processing. Recovery does not
  regenerate a ready proxy. Use the separate `processing/retry` contract for
  failed proxy processing, then explicitly request analysis if needed.
- Any detection/event `running` state or outstanding processing/detection/event
  job ID blocks dispatch, even without a recent timestamp. An orphaned running
  job is not assumed dead: it requires worker reconciliation/support, not an
  overlapping retry. Completed detection with missing/invalid tracks also
  requires support rather than silently rerunning expensive detection.

## Frontend response contract

`202` returns the unchanged `ShotEventsRead` shape: `status`, `events`, `plays`,
`has_plays`, `play_coverage`, `box_score`, and `teams_guessed`. It acknowledges a
claimed attempt, not successful dispatch, completion, or accuracy. A dispatch
failure is recorded on the upload and can already be visible in that response.
Poll the existing film detail and events GET endpoints; do not automatically
POST again on `failed`, a timeout, or a lost response. Disable the retry button
while a request or analysis stage is in flight.

`409` returns `{"detail": "..."}` for disabled configuration, unfinished intake,
invalid source/tracks, an active/unresolved job, or a lost atomic claim. Refresh
state and show the detail; do not automatically retry. Authentication and scope
remain `401`/`403`/`404` as before. There is no new capability/schema field.

An existing completed event result may keep review `status: ready` while
detection is retried. Inspect upload `detection_status`, `events_status`, their
errors and job state to distinguish progress from review availability. Event
reruns return `pending` while running, but retained event rows or `events_url`
results keep their existing score/coverage visible even if the new attempt fails. Never
hide existing events solely because the latest attempt is pending/failed.
No output availability implies model accuracy or coach verification.

## Safety and limits

Row locking plus conditional stage claims prevent competing successful
dispatches. No new automatic backfill/retry loop is introduced; existing worker
polling, handoffs and bounded timeout handling are unchanged. Explicit detection
retries increment the existing attempt counter rather than resetting it.
Proxy, film, segments, clips, tracks, event artifacts, metadata and coach
corrections are not deleted/reset by recovery. Successful event replacement
continues to use existing reviewed-category preservation rules. There is no
idempotency token: after an attempt finishes or fails, another deliberate POST
can start another attempt. A process crash after remote spawn but before the
database commit remains an existing dispatch atomicity limit; recovery never
clears an unresolved running claim to work around it.
