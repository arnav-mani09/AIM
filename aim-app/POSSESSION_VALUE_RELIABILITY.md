# Legacy possession editor value reliability

## Shot refresh recovery follow-up

The editor previously launched post-save and post-delete refreshes without a
rejection handler. A failed read produced an unhandled rejection despite a
successful mutation. Two refreshes could also finish out of order, letting the
older shot list and chart overwrite the newer server snapshot.

Refreshes now carry a monotonically increasing request revision. Only the latest
request may update the list, chart, pending status or error. Effect cleanup
invalidates old refreshes. Read failure keeps the existing workspace visible and
shows a sanitized warning with a read-only retry; retry never repeats the saved
mutation. The warning explicitly says saved changes may not yet be visible, rather
than treating stale displayed data as current or claiming that saving failed.

`node scripts/check-possession-values.cjs` runs 70 actual-source mocked-hook checks.
The two added checks fail against `f7e0f70`: stale data overwrites the newer result,
and a rejected refresh escapes handling. They pass after the fix, including a
working retry, chart/list consistency, retained workspace, and no duplicate save.
TypeScript and targeted lint pass (three existing effect-state warnings). No
browser or live API behavior is certified by this offline harness.

### Linked-film playback states

The same editor used to show “No film linked” both while a linked film's URL was
loading and after a signing/network failure. A browser media error had no recovery
control. Loading and failed playback are now explicit states. A failure retains
the workspace and unsaved corrections, shows sanitized feedback and offers a
fresh signed-URL request without reloading shots. A truly unlinked game still
supports manual logging and sends no playback request.

Four additional actual-source checks cover pending URL loading, failed URL
recovery, media-error recovery and truly missing film. The first three fail
against `633cfbe`; all four pass after the fix. Retry preserves the draft and
does not repeat a save or shot-list read. These tests simulate media events and
APIs; they do not exercise an actual browser, signing provider or video decoder.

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
- Switching records and cancelling clear that choice. Successful saves clear it
  only if the submitted draft has not changed while saving.
- Existing missing player/zone fields do not force coaches to classify records
  before saving unrelated edits; absent fields are omitted, not sent as null.
  This does not make otherwise inaccessible possessions accessible to the API.
- New manual shots still require a player and zone and retain the explicit
  two-point default and zone-based two/three-point behavior.
- Team/game routing, roster permissions, and the in-flight roster save lock
  remain unchanged. There is no bulk review or migration requirement.

## Submission and late-save races

Baseline `392da43` preserves unresolved values but its `handleSubmit` has no
synchronous lock. Setting React `formStatus` and disabling the rendered button
does not guard a second invocation of the same rendered submit handler. Actual
TSX repros invoked that handler twice before resolving either mocked API call:
both POST and PATCH issued two requests. This demonstrates duplicate client
requests, not backend duplicate rows or statistics (not exercised here).

The same baseline unconditionally resets the form after a successful request.
A deferred PATCH followed by newer notes and an explicit 3 pt choice reset
the newer notes to `""` on resolution. Switching records or cancelling into a
new manual draft also lost the newer draft. Deferred failures attached the old
request's error to a newer same-scope draft.

The bounded fix adds two component-local refs:

- A synchronous possession save lock rejects additional submissions, including
  same-render calls, until the request settles. Validation precedes acquiring
  the lock; `finally` releases it on success or failure. The rendered Saving
  state remains in place; draft controls, edit selection, and cancel still work.
- A monotonically increasing draft revision tracks every shot-field action,
  edit/reset, and roster-driven player selection. Only an unchanged submitted
  revision may reset the draft or receive a save error. Even choosing the same
  value/zone or reopening the same record is a newer deliberate action. A stale
  completion releases the loading state but preserves the newer draft and its
  explicit-value intent. A current failure keeps the draft and permits retry.

Successful writes still refresh the logged records/chart for their captured
team/game, even when a newer draft is retained. The existing keyed
`GameBreakdown` boundary isolates refs and state on team/game navigation; it is
not replaced by a global lock. No request cancellation, backend idempotency,
cross-tab protection, refresh ordering redesign, or server-statistics claim is
part of this fix.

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
mock records. Deferred API promises control completion and rejection order.
The actual exported route wrapper supplies the child props and key; the mock
renderer models keyed remounts and effect cleanup. The VM shares `Error` with
the mocked API so request failures exercise the actual `instanceof Error`
branch. Each check has a timeout so unresolved work cannot silently exit green.
Unexpected imports/network access fail; no browser, server, or dependency
install is needed. This is not a backend or real-React integration test; the
omission contract described above is retained from the prior value audit.

To run the same assertions against the save-race baseline (from `aim-app`):

```sh
baseline=$(mktemp /tmp/aim-possession-before.XXXXXX.tsx)
git show '392da43:aim-app/app/dashboard/games/[gameId]/breakdown/page.tsx' > "$baseline"
node scripts/check-possession-values.cjs "$baseline"
unlink "$baseline"
```

Before touching the page, the first three new checks failed: POST attempts
`2 !== 1`, PATCH attempts `2 !== 1`, and newer notes `'' !== 'Newer notes'`;
all 36 existing checks passed. With the expanded suite, `392da43` exits 1:
38 checks pass and 26 fail. The fixed page passes all 64 checks. Coverage
includes same-render and rerendered duplicate submissions; successful and failed
completion, lock release, and retry; every draft-field action (including same
choices), record switch/reopen, cancel-to-manual, roster-driven selections,
and separate team/game navigation while both scopes have pending requests.

The original value regression against `4a56ec4` was
`Unrelated edit changed null to 2` (`2 !== null`). Retained coverage includes null/absent/unsupported
and known values; notes, player, result, and timestamp changes; explicit value
and zone choices (including same-value choices); missing legacy fields; edit
switch/cancel/save resets; manual-create validation; unknown/unsupported labels;
read-only roster access; and duplicate in-flight roster-save prevention.

## Validation

The prior value audit recorded parent backend checks verifying omitted values remain null/unsupported
through real in-memory PATCH routes and explicit 2/3 choices replace them:
`tests.test_game_boundaries` plus `tests.test_legacy_stats` pass 18 tests under
OS-level network denial. Those backend checks were not rerun for this save-race
audit; no backend files were read, changed, or executed for this work.

```sh
./node_modules/.bin/tsc --noEmit --incremental false
./node_modules/.bin/eslint 'app/dashboard/games/[gameId]/breakdown/page.tsx' scripts/check-possession-values.cjs
git diff --check -- 'app/dashboard/games/[gameId]/breakdown/page.tsx' scripts/check-possession-values.cjs POSSESSION_VALUE_RELIABILITY.md
```

The parent hooks-registration fix (`4a56ec4`) allows ordinary targeted lint;
no plugin workaround is needed. TypeScript passes; targeted lint has no errors
and retains three existing `react-hooks/set-state-in-effect` warnings in the
page. Scoped `git diff --check` passes. Only the page, this harness, and this
document are owned by this audit; unrelated working-tree changes are untouched.
