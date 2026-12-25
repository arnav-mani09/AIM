# Review correction recovery

Review mutations have a single 30-second deadline covering response headers and
success or error JSON bodies. The client never replays mutations automatically.
A timeout, connection failure, or unreadable confirmation does not prove failure:
refresh and inspect the latest review before deliberately retrying.

Shot/play additions, manual possession additions, and team swaps persist unresolved
UUIDs in sessionStorage before sending. Keys are WebCrypto SHA-256 digests of the
token, team, resource (film/game), and operation; raw tokens are never stored.
The original payload is stored with its UUID. Playback advance, selection changes,
remount, and reload in the same tab cannot rotate a shot/play retry or resample its
time. Swap retries retain the original UUID until acknowledgment. The backend must
support the existing optional client_request_id contract for deduplication.

Manual draft revisions alone never rotate an unresolved addition. Re-submitting
the same values reuses the persisted payload and UUID; different values are blocked
with instructions to restore the original draft or explicitly abandon it. Both pages
provide a clearly warned abandonment action for additions only: inspect saved data
first because abandoning an uncertain save can create duplicates. The next submission
then starts a genuinely new event. Swaps cannot be silently abandoned.

Missing crypto, blocked/quota-exhausted storage, corrupt intent records, and failed
write/readback preparation fail closed with actionable errors, before any API call.
Only confirmed success in the still-current scope clears the matching stored UUID;
late scope responses and ambiguous failures leave it intact. Old confirmations cannot
erase a replacement intent. Local review rows are deduplicated by returned event ID.
Session storage is tab-scoped, not cross-tab/device durable; closing the tab or
clearing browser storage loses recovery identity. Inspect saved data in that case.

The three-argument swap API remains bodyless. Only a provided fourth request ID
sends JSON. Development initial-read fallback and explicit mock mode remain;
ambiguous real writes never silently switch to mock data. Point normalization,
scope isolation, synchronous write locks, and newer manual draft retention remain.

Offline validation: `npm run test:review-mutations`,
`node scripts/check-correction-intents.cjs`,
`node scripts/check-review-recovery.cjs`,
`node scripts/check-possession-values.cjs`, and `npx --no-install tsc --noEmit`.
