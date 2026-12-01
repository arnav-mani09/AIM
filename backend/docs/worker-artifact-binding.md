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

## Event-analysis source film

Event dispatch also supplies the exact original film key from the refreshed
upload as the worker's existing `film_key` keyword argument. The worker no longer
needs filename discovery for normal backend-dispatched jobs. An unavailable
original download still follows the worker's no-film path, rather than silently
substituting a different movie.

When a result reports a non-null `film_key`, collection requires exact equality
with the upload's original or owned playback-proxy reference. This preserves
compatibility with older jobs that used the proxy while rejecting an unrelated
source before event replacement. Missing/null film keys remain compatible with
legacy or no-film results; they do not certify source identity or classification
accuracy. Legacy records without a resolvable original source can still use the
worker's constrained discovery fallback.

Three regressions first reproduced missing exact-source dispatch, stale source
dispatch, and acceptance of events reporting another film. Additional controls
cover original, proxy, null and omitted source reports. No file contents, hashes,
remote deployment, or basketball accuracy were verified by these checks.
