# Event-result validation before persistence

The event collector validates worker event calls and its output key before
replacing any drafted events or publishing `events_status=done`. The direct
`load_events` service also validates before querying or staging replacements.
No coach confirmation or labeling step is added.

Previously, an omitted `events` field or an empty object became an empty
successful extraction and erased existing drafts. Other malformed calls could
fail during replacement or later response serialization, leaving the job
running and interrupting collection of other films in the polling batch.

The internal schema requires an explicit event list, finite nonnegative times,
known event/team/shot kinds, finite confidence in `[0, 1]`, explicit boolean shot
outcomes, integral jersey numbers when supplied and finite optional court
coordinates. Shot and non-shot fields must be consistent. Legacy events without
`type` still default to shots; non-shot calls may omit their unused shot fields.
Extra diagnostic fields are preserved in original event dictionaries rather
than replaced with the validation model's reduced view.

The collector records a generic failure message and clears the completed job ID
for invalid payloads, while retaining existing event rows, metadata and output
reference. It does not log the invalid payload or automatically rerun a paid job.
Other films in the poll batch continue. A genuinely successful explicit empty
list remains valid and retains existing reviewed-group preservation policy.

## Verification

```sh
cd backend
.venv/bin/python -m unittest tests.test_worker_event_results tests.test_shot_events tests.test_film_processing -v
```

Eleven focused regressions cover missing/invalid lists, missing transport/key,
invalid later calls, invalid numeric/categorical/geometry values, pre-mutation
validation, successful empty extraction, shot/play/hidden-event compatibility,
and continued collection of a second film after an invalid first result. All
fixtures use temporary SQLite databases and mocked Modal; no live state changes.
An additional cross-environment smoke check accepted four real `build_events`
outputs from synthetic/mocked rule inputs, including every event type, successful
empty extraction and failed/skipped possession extraction. No film inference ran.

This is a structural call contract, not adjudication of basketball outcomes,
duplicate-event detection, full-film coverage certification, or validation of
every diagnostic metadata field. Valid-looking incorrect calls still require
better models and independent evaluation. Hidden assists/steals remain hidden.
