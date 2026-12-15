# Clip playback and request-scope reliability

## Namesake summary identity

Clip player summaries now support optional player/team IDs, team labels and
jersey strings. The page uses player IDs as row keys and renders available team
and jersey labels without coercing `00` into `0`. Older payloads without those
fields still display their names and counts. The backend independently groups
by player ID, rather than merging namesakes into one person's total.

The actual-source harness adds three checks: distinct keys for namesakes, exact
jersey/team display, and old-server compatibility. Before the UI change two
failed; afterward all 16 clip checks pass. The complete reliability command
passes 22 multipart tests and 133 other checks. TypeScript passes; targeted lint
has zero errors and one unchanged effect warning. No browser/DOM, live API,
storage, model inference or deployed compatibility verification is claimed.

## Reproduced failures

The clip detail route retained metadata and a signed playback URL when its team or
clip parameters changed. Metadata reads had no cleanup guard, so a late response
could replace the selected clip's title/stats, or an old failure could hide it.
Even when the new metadata arrived correctly, the video could use the previous
clip's signed URL until the new signing request finished.

Pending playback was presented as a failure rather than loading. Failed signing,
failed media playback, and failed metadata reads offered no in-place recovery.
At a source clip's end, pressing the native play button immediately hit the same
end boundary instead of replaying the clip.

## Changes

- Key the state-owning content component by team and clip, clearing metadata,
  playback URL, errors, and video refs on navigation.
- Ignore metadata and playback settlements after their effects are cleaned up.
- Distinguish pending video signing from a confirmed preview failure.
- Add independent metadata/video retries. Video retries request a fresh signed URL
  without refetching or discarding the selected clip's details.
- Expose retry after a media-element error, not only an API signing failure.
- Restart a completed source clip at its start when play is pressed; resuming in
  the middle retains the current position.

Standalone clips still start at zero. Existing source-clip end stopping, notes,
stats, possession context, and navigation remain available. Loading and error
messages use status/alert semantics; recovery buttons have explicit labels.
No backend contract, model/stat formula, review requirement, dependency, or
production configuration changed.

## Reproducible verification

From the repository root:

```sh
git show b1fced3:'aim-app/app/dashboard/clips/[clipId]/page.tsx' > /tmp/aim-clip-detail-before.tsx
node aim-app/scripts/check-clip-playback.cjs /tmp/aim-clip-detail-before.tsx
node aim-app/scripts/check-clip-playback.cjs
```

The baseline produces **4 passes / 9 failures**. The fixed route passes all **13**
actual-source checks. The script transpiles the real TSX and uses a keyed,
cleanup-aware mocked React runtime with independently controlled deferred API
responses. Cases cover team-only and clip navigation, stale success/failure
settlements, metadata/URL isolation, loading, both retries, media failure, replay,
mid-clip resume, standalone playback, and existing end-boundary behavior.

The following also pass:

```sh
node --check aim-app/scripts/check-clip-playback.cjs
node aim-app/scripts/check-unknown-points.cjs
node aim-app/scripts/check-possession-values.cjs
cd aim-app
./node_modules/.bin/tsc --noEmit --incremental false
./node_modules/.bin/eslint --plugin react-hooks 'app/dashboard/clips/[clipId]/page.tsx'
```

All three actual-source harnesses were also run with OS-level network denial.
Scoring compatibility checks pass **30** and **64** assertions respectively.
Targeted lint has zero errors and one existing `setToken` effect-state warning.
Whitespace checks pass. No browser, network/API calls, installs, inference,
database writes, uploads, or deployment were used.

## Limits

Mocked React checks do not prove DOM/browser integration, focus behavior, native
video timing, codec/CORS support, or real signed-URL expiry recovery. Requests are
ignored after cleanup, not physically aborted through the existing API helpers.
Authentication retains the existing local-storage-on-mount behavior; this is not
a cross-tab token subscription. Source clip ranges still rely on server validation
and stored timestamps, not new source-PTS verification or access restrictions on
the full-film URL. No basketball-accuracy improvement is claimed.
