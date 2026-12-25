# Game and film stats navigation

Games now lists every matching linked film with a direct **automatic stats & plays** review link. The film library offers the same link for every video status: video readiness is not analysis readiness. Film IDs distinguish duplicate titles. The legacy game breakdown also loads linked films independently, above its manual loading/error state, so a failing manual chart does not block automatic review navigation.

## Source boundaries

- `/dashboard/film/{uploadId}/review?team={teamId}` is the existing film review, including automatic shots and coach corrections. Existing season/scouting surfaces consume their existing APIs; no counters or synthetic totals are added here.
- `/dashboard/games/{gameId}/breakdown?team={teamId}` retains its existing manual recorded-possession APIs, shot chart, editing drafts, roster permissions and playback. An empty manual shot chart is legitimate even when automatic film stats exist.
- Only exact `game_id` matches from the selected team's film listing are linked. No title matching, first-film shortcut, cross-film aggregation or manual/automatic record merging occurs. Existing film review team-side/analysis semantics are unchanged.
- Dashboard links reuse the existing token/team-scoped library result, loading, error and refresh. The legacy page makes one independent film-list request with cleanup on scope changes/unmount, retry and retained same-scope results on failure. No new API is required.

## Offline regression coverage

Run `npm run test:reliability --offline`, `npm exec --offline tsc -- --noEmit`, and scoped ESLint for the touched TSX/CJS files.

`scripts/check-game-film-stats.cjs` transpiles and executes the actual navigation and FilmLibrary TSX, including the real linked-film loading effect with deferred promises. Assertions cover:

- Two linked films (ready/processing), correct review URLs/team query, exclusion of unrelated and unlinked film, independent-film/source/readiness labels.
- Initial loading versus known empty versus listing error; retained links on refresh failure; refresh disabled while loading; processing error visibility.
- Successful list, failed refresh, retained results, retry recovery, team switch hiding prior results, late prior-team success/failure ignored, and account-token switch/failure.
- FilmLibrary review links for all statuses and separate manual links only for linked games.
- Integration source guards for dashboard scope gating and component wiring, legacy links appearing before manual loading/error branches, and preservation of the manual shot-chart fetch.

`scripts/check-possession-values.cjs` additionally executes the actual legacy page in three new integration cases: an empty manual chart keeps automatic navigation and manual logging; a pending manual chart keeps automatic navigation mounted; a failed manual chart also keeps it mounted. The nested automatic loader is stubbed in that harness and tested separately above. Its manual regression count is now 79 checks.

The existing reliability suite remains responsible for manual save/delete/refresh failures, drafts, unknown point values, review recovery and dashboard request races. New tests use synthetic API responses and lightweight React-hook/JSX mocks, not a browser or live backend. Dashboard wiring is source-guarded, not a full-page mounted interaction test. These tests do not prove worker execution, network authorization, production routing, visual layout or statistical accuracy; those require the separate composed backend smoke and a real coach walkthrough. Pending/error video links intentionally defer analysis loading/errors/recovery to existing film review.

Validation on December 23, 2026: the complete offline reliability command and TypeScript check pass. Scoped ESLint exits successfully with zero errors and three existing `react-hooks/set-state-in-effect` warnings in the legacy breakdown (token initialization, manual loading and playback reset). The new navigation component has no lint warnings.
