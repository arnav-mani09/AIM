# Worker result source binding

Collectors validate artifact names against the refreshed, locked upload before
publishing playback URLs, tracks, or events. The worker's existing naming contract
is unchanged:

- Proxy and thumbnail: source key without its final extension, followed by
  `.proxy-720p.mp4` and `.thumb.jpg`.
- Detection: the same source stem followed by `.tracks-{returned model}.json.gz`.
- Events: tracks key without `.json.gz` (or the final extension for legacy JSON
  tracks), followed by `.events.json`.

Exact equality is required, including directory components. Missing R2 source
references fail closed. Shape-only schema validation without context remains
available, but all three production collectors supply source context.

A rejected result uses the existing safe stage error, clears the stage job ID,
retains prior published artifacts and events, and does not block other uploads in
the polling batch. Direct event loading remains a payload operation, not a worker
transport operation, and does not require an artifact key.

Three new regression methods produced nine failures before the fix: unrelated
proxy, thumbnail, tracks, model-suffix, and event artifacts were accepted. Updated
positive fixtures use actual worker names. Tests cover current worker proxy and
detection function bodies, legacy/compressed event contracts, missing sources,
refreshed tracks references, and batch isolation.

Run offline from `backend`:

```sh
.venv/bin/python -m unittest tests.test_worker_processing_results tests.test_worker_event_results tests.test_film_processing -q
```

This is reference consistency, not content authentication. It does not establish
that an object contains the correct frames, hashes, or predictions, enforce an
approved model version, prevent same-key overwrites, or distinguish concurrent
attempts writing the same artifact. No basketball accuracy gain or live Modal/R2
verification is claimed.
