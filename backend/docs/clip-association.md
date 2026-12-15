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

Hydration independently revalidates game/team/source consistency and filters
stored links to the exact authorized game. Thus historical cross-game links cannot
populate list/detail stats. It resets stale in-memory context and summaries when
no safe stats exist. Reads do not delete or repair historical database links, and
independently filter their timestamp overlap as well.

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
