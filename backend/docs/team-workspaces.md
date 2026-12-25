# Team workspace API & frontend notes

## New backend capabilities

- `POST /api/v1/teams` – create a team + coach membership from an authenticated user body `{ name, level?, season_label? }`. Returns the membership payload with nested team fields.
- `GET /api/v1/teams` – list every membership for the authenticated user so the UI can render their workspaces (each item includes `role`, `joined_at`, and the team metadata).
- `POST /api/v1/teams/{teamId}/invites` – coaches/admins mint new invite codes by supplying `{ role?, expires_in_hours?, max_uses? }`. Response contains the generated code and limits so it can be copied in the UI.
- `POST /api/v1/teams/join` – accept an invite via `{ code }`, validating expiration and max uses, and returning the resulting membership.

Refer to `backend/app/api/v1/routes/teams.py` for implementation details.

## Invite validation and concurrent joins

Pasted invite codes trim surrounding whitespace and normalize ASCII case before
lookup. Codes accept 1–128 ASCII letters, digits, underscores or hyphens, matching
the generated-code alphabet; blank or malformed input returns 422. Valid unknown
codes still return 404. No authentication or membership requirement is relaxed.

New invites accept only the existing `member`, `coach`, and `admin` roles. Optional
usage/expiration limits must be strictly positive integers, not booleans or numeric
strings. Max uses fits a signed 32-bit database integer. Unrepresentable expiration
dates return a controlled 422 before code generation or persistence. Null limits
retain the existing unbounded behavior, and only coach/admin members mint codes.

Joins take the existing team-row transaction lock before reloading the invite and
checking its expiration, capacity and existing membership. This serializes joins
through different codes for the same team as well as a shared last-use code. An
already-existing member does not spend another use of an otherwise valid invite.
The counter increment and membership insert commit together. Failure rolls back
both. Expired/exhausted codes retain their existing 400 response even if the user
already belongs to the team; inactive/unknown codes retain 404.

`tests.test_team_invites` contains 13 offline API and deterministic two-session
SQLite tests. Against the original source they report 26 failed checks/subtests;
the revised suite passes, including last-use admission, complete use counting,
same-user/different-code races, failed-insert rollback, pasted codes and role/limit
validation. All 537 backend tests pass with network access denied. No schema
migration is required. The lock is a no-op `UPDATE team SET name=team.name`, shared
with cooperating roster/film writers. Direct database writers that bypass this
protocol remain outside its guarantee; live PostgreSQL concurrency is unverified.

## Roster management

Team membership responses include `can_manage_roster`, computed from the same
owner/coach/admin policy that authorizes roster writes. Clients use it for roster
controls; it does not grant invite-management or other unrelated permissions.

- `GET /api/v1/teams/{teamId}/players` remains available to all team members and returns players sorted by name.
- `POST /api/v1/teams/{teamId}/players` creates a player and returns `PlayerRead` (`id`, `name`, `jersey_number`, `team_id`) with status 201. An exact existing name/jersey pair returns the existing player, still with status 201, only when that jersey identifies exactly one player; a jersey used by another player or ambiguous legacy duplicate jerseys on that team return 409.
- `PATCH /api/v1/teams/{teamId}/players/{playerId}` requires both `{ name, jersey_number }` and returns the updated `PlayerRead` with status 200. A jersey collision with another player on that team returns 409; missing players or player IDs belonging to another team return 404.
- Writes require team membership plus either the `coach`/`admin` membership role or ownership (`Team.created_by_id` matches the member's user ID). Other members and nonmembers receive 403 for writes. Owners created through the team API already receive coach membership.
- Both write bodies trim surrounding whitespace before enforcing nonempty strings and maximum lengths (name 100, jersey 10); invalid bodies return 422. Jerseys remain strings, preserving leading zeroes. Authorized POST/PATCH writes take the same team-row transaction lock before checking jerseys, serializing cooperating writes within a team. Exact POST retries reload current player fields. No database uniqueness constraint or schema migration is introduced: direct SQL and other writers bypassing this lock are not protected. Deterministic two-session SQLite regressions cover create/edit race combinations; live PostgreSQL concurrency remains unverified.
- Editing updates the existing player ID in place, preserving possession links and history. There is no roster delete endpoint or automatic ML attribution.

## Frontend integration roadmap

1. **Persist auth token** – continue storing the JWT from `/auth/login` so client-side requests to `/api/v1/teams` include the `Authorization` header (Next.js route handlers can proxy if we keep secrets server-side).
2. **Workspace list view** – call `GET /api/v1/teams` after login and render each membership (team name, season label, role). Provide CTA buttons for “Create team” and “Join via code”.
3. **Create team modal/form** – capture `name`, `level`, and `season_label`, post to `/api/v1/teams`, then push the new membership into local state so the dashboard updates instantly.
4. **Invite management UI** – inside a team detail page, allow coaches to click “Generate invite link”, hit `POST /api/v1/teams/{id}/invites`, and show the returned `code`, `max_uses`, and expiration. Optional copy-to-clipboard behavior.
5. **Join via code flow** – simple modal that hits `/api/v1/teams/join` with the user-entered code and, on success, adds the membership to state. Surface backend errors (expired/invalid) inline.
6. **Link clips & stats** – once teams exist on the frontend, scope film uploads, chat prompts, and stat dashboards by `team_id` so every feature knows which workspace data to show.

These steps let us demonstrate team onboarding immediately while we continue building clip uploads and AI chat on top of the same workspace identifiers.

## Raw film uploads

Film is stored in Cloudflare R2 (bucket `aim-film`, see `app/services/storage.py`) and referenced in the database as `r2://aim-film/<key>`. The browser uploads straight to R2 in 64 MB parts (`aim-app/lib/filmUpload.ts`); the file never passes through FastAPI.

- `POST /api/v1/teams/{teamId}/film/uploads` – start an upload `{ title, notes?, game_id?, filename, content_type, size_bytes }` (MP4/MOV, up to 5 GB). Creates the `game_upload` row with status `uploading` and returns `{ upload, part_size, part_count }`.
- `POST /api/v1/teams/{teamId}/film/{uploadId}/upload/sign` – `{ part_numbers }` → a signed R2 PUT link per part (valid 1 hour; the client signs each part right before sending it).
- `GET /api/v1/teams/{teamId}/film/{uploadId}/upload/parts` – parts R2 already has, so an interrupted upload resumes where it stopped.
- `POST /api/v1/teams/{teamId}/film/{uploadId}/upload/complete` – checks R2's parts against the expected size, finishes the upload, sets status `processing` and starts processing.
- `DELETE /api/v1/teams/{teamId}/film/{uploadId}/upload` – cancel an in-progress upload.
- `GET /api/v1/teams/{teamId}/film/{uploadId}/playback` – signed R2 link (valid 12 hours) the `<video>` element loads directly; supports seeking. Clips have the same at `/clips/{clipId}/playback`.
- `GET /api/v1/teams/{teamId}/film` and `GET .../film/{uploadId}` – list and fetch uploads.

The R2 bucket's CORS rules must list every frontend origin that uploads (currently `http://localhost:3000` and `https://aim-app-seven.vercel.app`).

### Processing (Modal worker)

When an upload completes, the backend starts `make_proxy` in the Modal app `aim-film` (`worker/film_worker.py`). It downloads the original from R2, writes a 720p H.264 proxy (`<key>.proxy-720p.mp4`, keyframe every 2 s) and a thumbnail (`<key>.thumb.jpg`) next to it, and returns the exact duration. The backend stores the job id in `game_upload.processing_job_id` and collects the result on page polls and every 20 s in a background thread (`app.main`), then sets `proxy_url`, `thumbnail_url`, `duration_seconds`, creates segments, and marks the upload `ready`. Playback serves the proxy once it exists. If Modal can't be reached, the upload falls back to ffprobe-only processing with no proxy.

- Deploy the worker: `backend/.venv/bin/modal deploy worker/film_worker.py`
- The worker reads R2 credentials from the Modal secret `aim-r2`.
- The backend authenticates to Modal with `~/.modal.toml` locally, or `MODAL_TOKEN_ID` / `MODAL_TOKEN_SECRET` env vars on Render.

### Segment / clip workflow

- `GET /api/v1/teams/{teamId}/film/{uploadId}/segments` – retrieve auto-detected or coach-created segments for that game upload.
- `POST /api/v1/teams/{teamId}/film/{uploadId}/segments` – create a manual segment (start/end seconds, label, notes). This is available now to unblock the editor UI.
- `POST /api/v1/teams/{teamId}/film/{uploadId}/segments/{segmentId}/publish` – promote a segment into a regular `Clip` tied to the team, preserving the source upload/timecode.

Planned: background worker populates `film_segment` rows automatically; the UI then lets coaches tweak those bounds before publishing to team spaces.
## Durable team creation request contract

`POST /api/v1/teams` accepts optional `client_request_id: string | null` in
`TeamCreate`; non-null values must be UUIDs (invalid values return 422). The
frontend should create one UUID per deliberate creation action, retain the same
UUID and payload across ambiguous network failures, and use a new UUID for a
new action. No frontend changes are included in this backend implementation.

Both first success and replay return HTTP 201 with the existing
`TeamMembershipRead` shape, including the original membership/team IDs. UUIDs
are canonicalized before persistence. Missing and explicit-null optional team
fields are equivalent; otherwise `name`, `level`, and `season_label` must match
exactly. Reusing a key with a changed payload returns 409. A key is scoped to the
authenticated creator, not the name or another user. Different keys can create
identically named teams. Missing/null keys preserve unconditional legacy creation.

The separate `team_creation_request` ledger reserves each creator/key via its
database primary key before inserting a team. Reservation, team, and coach
membership commit atomically. A competing insert waits for the winning
transaction, rolls back its failed reservation, then replays the persisted
membership or returns 409 on payload mismatch. A failed team/membership write
rolls back its reservation so the same key can retry. Removed memberships leave
a tombstone; retries return 409 rather than silently recreating access or a team.
Replay returns the existing membership's current state, not a response snapshot.

Requires authored migration `0019` after `0018`; see `db-migrations.md` for
release/rollback compatibility. This is local implementation, not a deployment
or a claim that any configured database has been migrated.
