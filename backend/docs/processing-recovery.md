# Film processing recovery

## Frontend contract

`POST /api/v1/teams/{team_id}/film/{upload_id}/processing/retry` requires the
normal authenticated team membership, has no request body, and returns `200`
with `GameUploadRead`. Only a failed proxy-processing upload with a stored R2
source and completed intake is queued. Dispatch runs after commit through the
existing background task; the background poller recovers committed queued rows
if the request process exits before dispatch. Poll the usual film detail/list
endpoint for progress. A successful response means queued, not worker success.

Processing and ready uploads return their current representation without a new
dispatch or mutation. Repeated clicks therefore do not restart active or
completed work. A new explicit retry resets the proxy attempt budget, not any
detection/event state. Source, proxy, thumbnail, duration, clips, segments,
shot events and statistics are retained. Existing segments are not regenerated.

Errors: `401` unauthenticated; `403` not a team member; `404` upload absent from
the requested team; `409` unfinished multipart/import intake, invalid stored
source, active worker on an error row, or an unidentified orphan worker.
Display the response `detail` for conflicts. Retry does not retry imports,
detection or event extraction, nor verify object existence with storage calls.

## Unidentified workers / interrupted fallback

A processing row with a started timestamp but no worker ID is not redispatched.
Detail/list reads and the background poller leave recent markers alone. After
the existing 45-minute `STUCK_AFTER` bound, they mark the row `error`, retaining
the marker and all results, with an actionable contact-support message. The
retry endpoint refuses this terminal orphan error: elapsed time does not prove
that an unidentified worker stopped. Support must confirm worker termination
before any manual recovery; there is deliberately no force-retry API.

Dispatch claiming continues to use the existing conditional database update;
retry admission uses the existing team-scoped row lock. No schema change is
required. SQLite offline tests cover state transitions and admission but cannot
prove PostgreSQL row-lock behavior. Worker spawn and database commit are not an
atomic distributed transaction; this change does not provide exactly-once
execution across a crash during worker dispatch.
