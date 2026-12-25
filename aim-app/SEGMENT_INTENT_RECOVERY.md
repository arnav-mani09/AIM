# Segment Save and Publish recovery

The film editor keeps UUID intent keys in memory. Save sends `client_request_id`
in the segment payload; Publish passes the UUID as the fifth API argument.
There is no automatic POST replay. After a bounded API failure, synchronous
submission locks release and the original error remains visible with uncertainty
and deliberate-retry guidance.

An unchanged draft retry reuses its UUID, including after response loss. Draft
edits (even edit-and-revert), an acknowledged save, or account/token, team, or
upload scope changes start a new intent. Publish keys are scoped independently
to account/token, team, upload, and segment, and retired after acknowledgment.
Leaving or reloading the editor loses these keys; this is not reload persistence.
Do not infer that a failed response means the server did not commit.

Newer drafts survive older successful requests. Abandoned-editor results are
ignored. Segment and published-clip lists merge by ID, preventing replayed IDs
from appearing twice. Existing playback and preview recovery stay independent.

The mounted editor rechecks stored credentials at commit and before accepting
mutation actions/results, and synchronizes on storage/focus events. Account
changes clear previous-account data, playback URL, intent keys and pending state.
An old request cannot release a replacement account's lock. A no-event local
storage change is caught on the next commit or mutation interaction; this is not
continuous monitoring of arbitrary storage writes between those boundaries.

Run `node scripts/check-segment-intents.cjs` from `aim-app`. This harness
transpiles the actual editor source and reuses the existing film-workspace hook
fixture with browser UUID support. It covers response loss, deliberate retry,
changed draft, acknowledgment rotation, account/team/upload scopes, synchronous
duplicate clicks, stale results, uncertainty copy, and ID deduplication. The
mounted account changes (not just fresh mounts), old-result lock isolation and
new-account request credentials. The parent-owned API supplies bounded header/body waits; this harness rejects its
deferred API calls to exercise the editor's failure/lock-release behavior.
