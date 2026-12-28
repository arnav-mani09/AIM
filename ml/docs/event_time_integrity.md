# Preserve observation times at worker publication

## Demonstrated defect

Both shot and possession adapters rounded event timestamps to two decimals.
The final validator also rounded the game-window endpoints. This lost supplied
time precision after the track/shot rules had already selected their evidence:

- Shots at `1.001` and `1.004` became the same exact event identity and caused
  the required shot batch to fail duplicate validation.
- Two turnovers at those distinct times similarly became duplicates; the
  optional possession batch was discarded and its coverage became unavailable.
- A 120-FPS timestamp `1 / 120` became `0.01`; other sub-centisecond observations
  moved too. Exact game-window endpoints were not preserved in published rows.
- With the window `[1.004, 1.006]`, outside possession times `1.0039` and
  `1.0061` rounded into the rounded interval and passed validation.

These are synthetic boundary/identity reproductions, not evidence that two
physical shots occurred milliseconds apart or that these failures occurred in
the existing development films.

## Bounded fix

`worker/shot_events.py` and `worker/possession_events.py` preserve event times as
floats without decimal rounding. Final validation uses the original inclusive
window. The existing exact duplicate check is unchanged. Confidence rounding,
thresholds, identity/team rules, point-value provenance and coverage policies
are unchanged. Assists and steals remain hidden.

The adapters preserve their supplied times; this does not recover source PTS,
undo any earlier upstream quantization, or establish source/proxy alignment.
Existing persisted events and cached artifacts are not rewritten. Consumers
must not assume event timestamps always have two decimal places.

## Verification

Before the production change, the eight methods in
`worker/test_event_time_integrity.py` produced six failures and one error. After
the change, all eight pass. Two existing adapter tests now expect the original
`10.126` / `10.123` instead of their rounded values; their other assertions are
unchanged.

```sh
python3 tools/check_coach_demo.py --suite pipeline
```

All **900 ML/worker tests pass** under the runner's clean environment, socket
guards and macOS OS-level network denial. Controls preserve default 10-FPS
times, exact duplicate rejection, unknown scoring and hidden-event flags.

An additional two-runtime synthetic probe exported actual `build_events` JSON
from the ML environment and ingested it with the backend's actual completed-job
collector using disposable SQLite. Two unknown shots plus two turnovers at
`1.001` / `1.004` persisted at their original times. Collection completed,
category coverage matched, and every shared worker/backend box-score field
agreed. The backend fixture's pre-existing team-swap metadata was explicitly
cleared for this unswapped comparison; backend-only split counters were excluded
from the shared-field comparison. Temporary output:
`/tmp/aim-event-time-worker-result.json`.

No inference, film decoding, training, real artifact updates, live database,
migration or deployment was performed. This establishes synthetic publication
correctness, not improved basketball accuracy or live interoperability.
