# Possession evidence availability

## Coach-facing failure

The v2 possession adapter previously reported complete extraction whenever its
rules returned without an exception. A synthetic tracked game with every ball
detection removed had zero holder runs, yet published numeric rebound/turnover
totals. A returned timeline alone is insufficient: the rules can construct one
without observed holder control. Successful execution is not evidence of zero
rebounds or turnovers.

## Bounded fix

`worker/possession_events.py` now reports unavailable rebounds and turnovers when
there are no holder runs or no resolved possession timeline. It emits no
possession events in those cases, including inferred fallbacks; validated shots
remain independent. Diagnostics identify the missing evidence without source
URLs. Nonempty holder/timeline extraction retains existing tracker-color
fallback, confidence tiers, and hidden assist/steal behavior.

`worker/shot_events.py` honors the producer's `info.play_coverage` per category,
including partial coverage, instead of promoting every successful result to
complete. Explicit malformed coverage rejects the optional batch before any
events are appended. Producers omitting this field retain the legacy successful
extraction behavior. Unavailable categories produce null box-score totals;
partial categories retain their detected subtotal with partial coverage.

## Offline verification and limits

Run the synthetic regressions without private configuration or networking:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -m unittest \
  worker.test_shot_events worker.test_possession_events \
  worker.test_possession_color_integrity -q
```

Tests cover missing holders, missing timeline, retained unknown-value made shots,
independent partial/unavailable categories, invalid coverage, and valid empty-event
and tracker-color fallback controls. Existing color fixtures now supply a
nonempty timeline when testing successful possession extraction.

The focused command passes 70 tests. The broader offline run passes 201 tests,
adding worker artifact/source/checkpoint contracts and ML player-stat,
insight-point, point-geometry, rebound, and contested-evidence suites.

This is a minimum evidence gate, not a full-film coverage or accuracy measure.
Nonempty evidence can still be sparse or wrong; `complete` denotes completed
extraction, not certified event recall. No confidence calibration, real-film
evaluation, inference, cache refresh, or deployment was performed. This does not
remove the version-5 reader/migration rollout requirement documented in
`worker_point_availability.md`, establish untouched-game accuracy, or validate
remote checkpoint/runtime parity.
