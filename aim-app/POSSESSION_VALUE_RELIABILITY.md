# Legacy possession editor value reliability

## Scope and behavior

This change applies only to the manual game breakdown editor in
`app/dashboard/games/[gameId]/breakdown/page.tsx`. It does not change film
`ShotEvent`, scoring aggregation, the API, or stored historical records.
The page remains a Client Component, following `AGENTS.md` and the installed
Next.js `node_modules/next/dist/docs/01-app/03-api-reference/01-directives/use-client.md`.

Previously, opening an existing possession used `shot_value ?? 2`, and every
save sent that value. A notes/player/result/timestamp edit could therefore
silently replace an unknown value with two points. Unsupported numeric values
were also resent despite the update schema accepting only 2, 3, or null.

- Opening an edit retains an existing numeric value or displays Unknown for
  null/absent values. Unsupported numbers are labeled Unsupported, not 2pt/3pt.
- Editing unrelated fields omits `shot_value` entirely, including for existing
  known values. Unknown and unsupported values remain untouched on the server.
- Only clicking 2 pt/3 pt or deliberately selecting a court zone establishes a
  new value. Selecting the same value or zone is still an explicit choice.
- Switching records, cancelling, and successful saves clear that choice.
- Existing missing player/zone fields do not force coaches to classify records
  before saving unrelated edits; absent fields are omitted, not sent as null.
  This does not make otherwise inaccessible possessions accessible to the API.
- New manual shots still require a player and zone and retain the explicit
  two-point default and zone-based two/three-point behavior.
- Team/game routing, roster permissions, and the in-flight roster save lock
  remain unchanged. There is no bulk review or migration requirement.

## Existing update contract

`lib/teamApi.ts` serializes the update payload with `JSON.stringify` for PATCH.
`backend/app/schemas/possession.py` defines optional `shot_value` on
`PossessionUpdate`; non-null inputs must be 2 or 3. In
`backend/app/api/v1/routes/games.py`, `update_possession` uses
`payload.model_dump(exclude_unset=True)` and assigns only supplied fields.
Consequently omission preserves the stored value, whereas sending null would
explicitly clear it. The fix uses omission and does not redesign this contract.
Existing team membership, player ownership, and review permissions still apply.

## Offline regression reproduction

From `aim-app`, with the already-installed dependencies:

```sh
node scripts/check-possession-values.cjs
```

The harness transpiles the actual page TSX and renders it with mocked React
hooks/JSX, navigation, and API boundaries. It exercises the actual rendered
handlers, serializes mock request bodies, and applies supplied PATCH fields to
mock records. Unexpected imports/network access fail; no browser, server, or
dependency install is needed. This is not a backend or real-React integration
test: server omission semantics were separately inspected in the source above.

To run the same assertions against the pre-fix `4a56ec4` source (from `aim-app`):

```sh
baseline=$(mktemp /tmp/aim-possession-before.XXXXXX.tsx)
git show '4a56ec4:aim-app/app/dashboard/games/[gameId]/breakdown/page.tsx' > "$baseline"
node scripts/check-possession-values.cjs "$baseline"
rm "$baseline"
```

Observed before: exit 1, `Unrelated edit changed null to 2` (`2 !== null`).
Observed fixed: all 36 checks pass. Coverage includes null/absent/unsupported
and known values; notes, player, result, and timestamp changes; explicit value
and zone choices (including same-value choices); missing legacy fields; edit
switch/cancel/save resets; manual-create validation; unknown/unsupported labels;
read-only roster access; and duplicate in-flight roster-save prevention.

## Validation

Parent backend checks also verify that omitted values remain null/unsupported
through real in-memory PATCH routes and explicit 2/3 choices replace them:
`tests.test_game_boundaries` plus `tests.test_legacy_stats` pass 18 tests under
OS-level network denial. No backend production change was needed.

```sh
./node_modules/.bin/tsc --noEmit --incremental false
./node_modules/.bin/eslint --plugin react-hooks 'app/dashboard/games/[gameId]/breakdown/page.tsx' scripts/check-possession-values.cjs
git diff --check -- 'app/dashboard/games/[gameId]/breakdown/page.tsx' scripts/check-possession-values.cjs POSSESSION_VALUE_RELIABILITY.md
```

The explicit lint plugin flag works around the existing react-hooks plugin
registration issue. TypeScript passes; targeted lint has no errors and retains
three existing `react-hooks/set-state-in-effect` warnings in the page.
