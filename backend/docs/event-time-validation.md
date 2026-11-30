# Film event timestamp validation

## Reproduced corruption

The previous worker-result and manual-event validators required nonnegative,
finite timestamps but did not relate them to the film duration. A 600-second
event on a film with a known 60-second duration could replace valid model drafts,
be added manually, or be saved with another correction. Those impossible events
then participated in points, rebounds and other statistics.

Five regressions reproduced this acceptance before production changes: worker
collection, direct event loading, manual shot creation, manual play creation and
a mixed timestamp/outcome PATCH. The worker incorrectly completed successfully;
the manual mutations returned 201/200 instead of rejecting the invalid time.

## Shared bounded check

`shot_events.validate_event_time` rejects timestamps beyond the stored positive
film duration plus one second. `_finish` currently stores duration as an integer,
truncating the source's subsecond tail; that one-second allowance avoids claiming
more precision than the database retains. Exactly `duration + 1` remains accepted;
larger values are rejected. This is a coarse corruption guard, not proof that
every accepted timestamp occurs before the source's exact final frame.

- Collection validates all shown and hidden worker events before replacement.
  Invalid results mark the event step failed, clear its job ID and retain prior
  event rows, metadata and artifact URL. Other films in the poll batch continue.
- Direct event loading performs the same check before staging deletes or inserts.
- Manual shot/play creation and timestamp PATCHes return 422 before modifying
  data. PATCHes containing other corrections fail atomically with an invalid time.
- Unknown or nonpositive duration does not invent a limit. Existing finite and
  nonnegative schema validation remains unchanged.
- Legacy out-of-range rows are not silently deleted or relocated. Corrections
  that do not supply a new timestamp, including deletion, still work.

No new coach confirmation gate, migration or model threshold is introduced.
Frontend callers already surface the API's error detail. This does not validate
game windows, halftime, source identity, clock alignment or basketball outcomes.

## Verification

Focused suites:

```sh
cd backend
.venv/bin/python -m unittest tests.test_worker_event_results tests.test_shot_events -q
```

Coverage includes worker and manual rejection, no partial writes, preservation of
existing stats/metadata, shown and hidden play types, poll-batch isolation,
unknown duration, the bounded rounding allowance and valid subsecond tails.
All **350 backend tests** pass with socket connections explicitly forbidden.
Tests use temporary/in-memory SQLite and mocked worker results; no live database,
Modal job, real film or storage operation is required. Real basketball accuracy
and live PostgreSQL behavior are not measured by these tests.
