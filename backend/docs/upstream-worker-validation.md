# Proxy and detection result validation

Proxy and detector results are validated before publishing output references,
changing downstream status, or generating segments. This complements the event
validation documented in `worker-event-validation.md`.

The previous collectors assumed every successful Modal return had valid fields.
Missing keys could leave a job running and interrupt the poll batch repeatedly;
blank keys or invalid detector counts could instead publish unusable references
and start event extraction. Proxy handle-construction errors also occurred
outside the existing failure handler.

## Consumed contracts

- Proxy results require nonblank string `proxy_key`/`thumbnail_key` and finite,
  strictly positive numeric `duration_seconds` within the database integer range.
  Boolean or string durations are rejected. Valid fractional durations remain
  accepted; existing integer-duration persistence is unchanged.
- Detector results require nonblank string `tracks_key`/`model`, positive integer
  `frames`, and nonnegative integer `tracks`. A valid observed frame stream with
  no tracks is not the same as a zero-frame decode. The worker already emits
  these fields; no worker protocol deployment change is introduced here.
- Additional timing/debug metadata remains allowed. Validation checks the
  consumed metadata, not object existence, complete film coverage, tracker
  identity, every diagnostic field or basketball accuracy.

Invalid returns now record a generic stage failure and clear the completed job
ID. Previous assets, durations, event rows and event metadata are retained. A
detection failure leaves playback ready. No downstream job is launched and no
invalid payload is logged. Other films in the batch continue, without requiring
a coach to keep a page open. These failures do not trigger automatic paid retries.

Proxy handle construction is now inside the existing exception handler, alongside
retrieval. Existing worker exceptions still follow their prior error-reporting
policy; payload validation does not redesign exception-message sanitization.

## Offline verification

```sh
cd backend
.venv/bin/python -m unittest tests.test_worker_processing_results tests.test_film_processing tests.test_worker_event_results -v
```

Twelve new regressions cover missing fields/returns, invalid durations/keys/model
names/counts, preserved reviewed data, valid fractional durations, valid zero-track
observations, proxy handle failures and continued proxy/detection poll batches.
The initial nine-test suite produces 30 failures and 10 errors on the original
collectors, including individual invalid-value subtests. Positive controls
preserve valid output and downstream launch behavior.
The current `_make_proxy` and `_detect_players` function bodies are also executed
in isolation with mocked storage, encoding and vision; both emitted dictionaries
pass the new consumer schemas. This is producer-contract coverage, not inference
or deployment equivalence.

Tests use temporary SQLite databases and mocked worker/storage calls. They do
not fetch film, run inference, certify deployed-worker equivalence or prove
release readiness. Existing migration, worker deployment, R2 and model-evaluation
gates remain separate. No schema migration or coach confirmation step is added.
