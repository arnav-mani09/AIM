# Model timebase correctness

## Owned fix: preserve observation timestamps

`worker/vision.py:detect_and_track` rounded each observation timestamp to two
decimal places even though `read_frames` supplies `index / fps`. Track span
timestamps were not rounded, so spans and their corresponding observations
could disagree. At 120 sampled fps, observations 3 and 4 both became `0.03`.
Passing observation 3's serialized timestamp to the existing
`shot_split.frame_at` returned observation 4's boxes instead.

Synthetic detector outputs demonstrated this without model inference or video
decoding. Before the fix, the initial tests produced six failing subtests:
five sample-grid cases (3, 30, 60, 120 and 240 fps) and the 120-fps lookup.
The default 10-fps compatibility case already passed.

The root fix is one line: store the supplied timestamp rather than rounding it.
There is no new resampling, clock, detector setting or threshold. Default worker
sampling remains 10 fps, and its existing observation values are unchanged.
The higher-rate reproduction establishes a supported-argument correctness bug,
not a failure observed in the current 10-fps cached games.

Regressions cover sample grids across a full and partial batch, JSON round-trip
lookup identity, matching track-span/observation endpoints, and unchanged
10-fps times, frame count and box order. The fixture supplies a deliberately
unrelated duration; emitted observations still follow the supplied frame stream,
not an assumed duration-derived frame count.

## Fixed: possession window includes an earlier frame

The original `ml/tools/possession.py:ref_handled` iterated from
`int(t0 * fps)` without checking each observation's timestamp against the
requested window. It can combine an excluded earlier frame with the only
in-window frame to satisfy its existing two-frame referee-contact condition.

Two CPU-only reproductions use 10-fps documents containing a referee and ball:

- Contacts at 1.1 and 1.2 seconds: `ref_handled(doc, 1.15, 1.2)` returns
  `True`, although only 1.2 is in the window. The control window `[1.1, 1.2]`
  correctly includes both contacts.
- The production turnover call uses `change - 6` and `change + 1.0`.
  For `change = 6.3`, the start is `0.2999999999999998`, and
  `int(start * 10)` is 2. Contacts only at 0.2 and 0.3 seconds therefore
  return `True`, although only 0.3 is in the requested window. This occurs
  even when the nominal change time is on the worker's default 10-fps grid.

The parent integration fixes this input-evidence boundary failure by bisecting
the actual ordered observation timestamps. Only observations in the inclusive
requested window can supply referee contact. The two initial expected-failure
decorators have been removed. A third regression covers the upper boundary:
at 50 fps, `0.58 * 50` truncates to 28 despite observation 29 occurring exactly
at 0.58. Timestamp lookup now retains that final observation. Empty, reversed
and wholly out-of-range windows remain false. All three demonstrated failures
pass after the fix without changing contact thresholds or inventing samples.
No claim is made that these synthetic contacts change a labeled real-game
turnover. The nearby `rebound_ref_handled` already checks observation time
explicitly; its behavior is not changed in this milestone.

## Existing cached data and limits

Read-only inspection of all five top-level JSON track documents containing
`frames` and `fps` in `ml/data/tracks` found zero observations more than
`1e-6` seconds from `index / fps`. All five use 10 fps: Menlo-Atherton v3
(71,440 frames), Mitty v4 and its stitched copy (63,040 each), and Riordan v4
and its stitched copy (59,560 each). These are three games and two derivative
copies, not five independent games.

This checks document-grid consistency, not complete or correct decoding. A raw
BGR stream exposes neither native frame PTS nor skipped-source-frame identity.
No film was decoded for this audit, and source/proxy temporal correspondence,
variable-rate seeking and duration coverage remain unverified. No duration-based
completeness guard or source-PTS guarantee is introduced. Existing decoder tests
exercise error propagation and preservation of complete pipe frames; they do
not certify those broader properties.

## Verification and accuracy distinction

```sh
ml/.venv/bin/python -m unittest worker.test_timebase worker.test_vision \
  worker.test_possession_events -q
```

Initial agent validation: **36 tests, zero failures/errors, two expected
failures** (the then-deferred possession-window reproductions). Restoring the original
timestamp serialization in memory, without changing the working tree, produces
eight failing subtests in the six-test timebase module, plus the same two
expected failures at that stage. The existing suite logs an OpenCV warning for its intentionally
nonexistent `/no/such/film.mp4` fallback fixture; no actual film frames are read.

After parent integration and completion of the parallel shot-adapter task,
`worker.test_timebase`, `worker.test_vision`, `worker.test_shot_events` and
`worker.test_possession_events` pass **66 tests with no expected failures**.
The temporary cross-task fixture failure from the initial broader run is no
longer present. The separate stat-adapter changes and their before-source
reproductions are documented in `stat_adapter_integrity.md`.

Broader socket-forbidden verification passes **408 tests across two processes**:
401 worker/ML tests together and seven rescan-safety tests in a fresh process.
The initial single-process 408-test run had one unrelated isolation failure:
`test_rim_rescan_safety` asserts `makes_eval` is absent from global
`sys.modules`, although another evaluator test imports it during discovery.
The isolated safety suite passes; this milestone does not change that existing
test or claim the single-process discovery is green. Syntax compilation and
`git diff --check` also pass.

These results establish deterministic software correctness only. No basketball
accuracy, identity quality, event recall, or coach-workload gain was measured.
No network access, installs, new inference, training, GPU work, cached-data
changes, deployment or historical-artifact changes were performed.

## Same-input cached compatibility replay

Parent integration compared the current referee-window behavior with source
from commit `8bd0734`, using complete cached Mitty/Riordan development tracks,
their existing split/window/holder documents and the game configuration. No
scoreboard labels were read. All nine distinct input-file hashes were unchanged.
Cached-holder possession events and timelines were identical: 106 events for
Mitty and 124 for Riordan, with no added/removed events.

Separately, the baseline and current shot adapter were replayed on identical
track documents with configured light-blue/white jerseys and no film. Both
replays used the same current possession rules to isolate adapter compatibility.
They returned identical events and box scores: 214 events for Mitty and 269 for
Riordan, including hidden events, with complete rebound/turnover extraction
coverage. Complete coverage here means extraction succeeded, not independently
verified accuracy. Film-derived identity/2-versus-3 evidence was not refreshed.

The local script and final hash-bound report are
`/tmp/aim-model-integrity-replay.py` and
`/tmp/aim-model-integrity-replay.json`. The initial harness lacked the worker
import path and used an unrelated jersey context, producing unavailable plays;
that excluded run is preserved in
`/tmp/aim-model-integrity-replay.initial.json`. Correcting the harness restored
actual possession execution; it was not a demonstrated production-model bug.
Neither cached replay establishes an accuracy gain or untouched-holdout result.
