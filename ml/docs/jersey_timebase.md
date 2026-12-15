# Jersey observation durations and empty results

`join_players` and its CLI report divided track observation counts by 10 even
when the input declared another sample rate. A 20-observation track at 20 FPS
was persisted as two seconds instead of one. These fields describe sampled
player screen time, not possession time or the entire track's wall-clock span.

Durations and CLI player-minute summaries now use the document's positive finite
`fps`. Missing FPS retains the legacy 10-FPS interpretation; an explicitly
invalid rate is rejected before output publication. The empty-track CLI path
also no longer divides by zero: it can successfully publish an empty player
artifact and report zero observed coverage.

No frame-count voting weights, thresholds, time windows, tracker identities,
model outputs, or historical artifacts are changed. Correctly declared 10-FPS
durations retain existing behavior. This does not validate the declared rate
against source PTS or establish correct player identities.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest ml.tools.test_jersey_timebase -v
```

Six synthetic tests reproduce 13 failing assertions/subtests and one empty-input
error before changes. They cover 10/20/30/50/120 FPS, missing/invalid rates,
actual CLI persistence, empty output, and existing-artifact preservation.
All pass after changes, without film, inference, training, or network calls.
