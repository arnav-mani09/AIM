# Clip association boundaries

## Explicit clip uploads

`POST /api/v1/teams/{team_id}/clips` still permits an omitted `game_id`.
When supplied, the game must exist and have the route team as its home or away
team. Foreign games, legacy games with neither participating team, and missing
IDs all return `404 Game not found` before any object-storage write or clip insert.
No title-based inference or teamless-game fallback is performed.

## Possession matching and historical stats

Automatic links require a clip team and an existing game in which that team
participates. A source-backed clip requires an existing upload owned by that
exact team. An explicit clip game must equal the source game; a null clip game
uses the source's current authorized game. This preserves clips created before
their source was linked to a game, without a coach repair step. Missing sources,
foreign sources, conflicting explicit games and unauthorized source games fail closed.

Matching uses only possessions with that game ID, valid nonnegative timestamp
ranges, and strict overlap with a valid clip range (`end > clip.start` and
`start < clip.end`). Touching endpoints do not overlap. Relinking replaces all
existing links for this clip, including clearing them when there is no safe game,
valid range, or overlap; it retains the service's existing commit behavior.

Hydration independently revalidates game/team/source consistency and queries
current overlapping possessions in that exact authorized game. Publication-time
`ClipPossessionLink` rows remain a derived snapshot, not the source of truth for
list/detail context. Historical cross-game links cannot populate stats, and an
absent link cannot hide a newly logged or retimed event. Reads reset stale
in-memory context and summaries when no safe stats exist; they do not commit,
insert, delete or repair database links.

The game is the event authorization boundary. Opposing-player and playerless
possessions within that game remain included. Player/team labels are hydrated
only when the referenced player's current team is one of that game's participating
teams. Historical references to unrelated or teamless players retain the event,
but return null player/team labels and do not populate player summary counts.
Both valid home and opponent players remain visible. This also clears stale
in-memory labels after a roster move; it does not reconstruct historical rosters,
rewrite player references, or repair wrong attribution within a correct game.

Three synthetic regressions reproduced four failing assertions before the label
guard. All 26 clip-boundary tests and all 523 backend tests pass afterward with
network access denied. Tests exercise detail/list responses, source-backed clips,
home-only games, roster moves, unchanged stored references, and retained home,
opponent and unassigned events. Test routes override authentication dependencies;
these results do not establish live authorization or actual historical data quality.

## Same-name player summaries

Summary counters use the validated player ID, not display name. Two home players
with the same name, or an opposing player sharing that name, retain separate
counts. The additive summary fields `player_id`, `team_id`, `team`, and
`jersey_number` identify each row. Existing `player` and `touches` fields remain;
top-four ordering is unchanged. The UI now labels these values as recorded events,
not ball touches. They are linked-row counts, not an additional touch detector.

The clip page keys rows by player ID and displays available jersey/team labels,
including the distinct `00` jersey string. It still reads older summary payloads
without those optional fields. This cannot split an already name-merged response
from an old backend or reconstruct player identity from names alone.

A synthetic backend fixture reproduced three namesakes merging into one row
before the fix. The actual-source frontend harness separately reproduced duplicate
keys and missing disambiguation labels. No database migration, stored-event edit,
model inference, or new identity assignment is involved.

After this fix, all 27 clip-boundary tests and all 524 backend tests pass with
network access denied. The frontend passes its 22 multipart tests and 133 other
actual-source checks, TypeScript, and targeted lint (zero errors, one unchanged
clip-page effect warning). These are in-memory/mocked checks, not live browser,
storage, authorization, or deployed-schema verification.

## Playback

The clip lookup remains scoped to the route team. A source-backed clip requires
the source upload to exist and belong to that exact team. An explicit clip game
must match; a null clip game follows the source. A non-null source game must also
pass the participation check. Invalid source
associations return `404 Clip video not found` without presigning anything, even
when the clip has a usable stored URL. Valid source playback prefers the source's
proxy and otherwise its original storage URL, never the clip's possibly stale URL.

A same-team source and clip with both game IDs null can still play, but cannot
produce possession stats. Standalone clips without a source retain playback of
their own stored URL, including unassociated uploads.

## Limits and verification

Possessions have no source-upload ID. Multiple uploads of one game therefore share
the game's timestamp coordinate space; these checks cannot prove which recording
a possession came from, align recordings, or prove timestamp accuracy. Clips are
not rewritten when their source later receives a game: the source's authorized
game is resolved on use for clips with no explicit game. Conflicting explicit
game assignments remain unavailable rather than being silently overwritten.
No migration or backfill is included.
Film publication itself is unchanged; malformed legacy associations can still be
copied into a clip row, but cannot supply stats or source playback through these
checks. Authentication and membership remain route dependencies. This does not
audit arbitrary storage URLs, other routes, or concurrent administrative changes.

Offline regressions use in-memory SQLite, mocked storage/signing, and blocked
socket connections:

```sh
cd backend
.venv/bin/python -m unittest tests.test_clip_boundaries -v
```

## Late event and game-association recovery

Publishing a segment before logging its events previously left the clip's
context permanently empty, even after refresh. Moving an event into a published
clip or associating the source film with a game later had the same failure.
The publication-only link table never received those new overlaps.

Read-time overlap derivation fixes all three paths without coupling every manual
or CSV writer to clip maintenance and without adding writes to GET requests.
New route-level regressions reproduce four failures against `47c2672`; after the
fix, all 93 focused clip, ownership, game-matching, manual-event and segment-request
tests pass. Controls cover edits out of range, touching endpoints, deletion,
foreign-game exclusion, unchanged stored links and a read-time commit guard.
Current context still requires a refresh; no live update channel is introduced.

No migration, backfill, automatic film-to-possession attribution or performance
guarantee is included. The overlap query reads current events for each clip;
large-cohort database performance and live PostgreSQL behavior remain unverified.

## Explicit rejections and unreviewed context

An explicitly rejected manual/CSV possession previously remained in clip context
and player counts, even though the game chart and recorded-confirmed-events
endpoint excluded it. Current hydration and new publication snapshots now exclude
`review_status="rejected"`. Reconfirming the event makes it visible on refresh;
existing stored links need not be repaired. A route regression demonstrates the
prior rejection failure, and a separate publication control covers an event
rejected before the clip was published.

Pending events remain available as recorded context, without a new coach-review
gate. Each context row adds optional `review_status`, and the UI labels pending
entries Unreviewed. Summary fields retain their existing API names for older
clients, but the UI calls them recorded events and explicitly distinguishes these
counts from ball touches and full-game statistics. Context without the additive
field remains readable without inventing a review status. This does not change
automatic film-level shot events or confirm/reject permissions.

Verification passes: 74 focused backend tests, 25 actual-source clip UI checks,
and the full offline checkpoint (736 backend tests, frontend reliability,
TypeScript and 866 ML/worker tests). The production webpack build also passes
with network denied, dotenv loading bypassed and Google's font responses mocked.
This is not browser, live database or font-rendering verification. Targeted lint
has zero errors and one existing clip-page effect warning.
