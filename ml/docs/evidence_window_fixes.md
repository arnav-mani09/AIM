# Evidence-window fixes

Parent verification reran the complete cached replay and confirmed the five
stillness-only differences below, identical possession events/timelines, and
preserved input hashes. The combined worker/ML suite passed 420 tests with
socket connections forbidden; the seven rescan-safety tests passed separately
because their existing module-import isolation assertion conflicts with broad
test discovery. This is correctness verification, not labeled accuracy.

## Scope and before-source reproduction

Baseline: `586f8ac`, including the parent's existing `ref_handled` bisect fix.
That function is unchanged. Only `ml/tools/possession.py`,
`ml/tools/shot_split.py`, `ml/tools/test_evidence_windows.py`, and this document
are changed. Work and cached replay used the existing `ml/.venv` on CPU.

The initial 14-test regression file was run **before editing model source**:
18 assertion failures, no errors. The final 19-test file was also executed
against both modules loaded directly from `git show 586f8ac:<path>` in memory,
with the before possession module importing the before shot-split functions:
25 failures, including subtests, and no errors. All 19 tests pass with the fix.
Aligned default-10-fps controls and unchanged referee contact requirements
pass against both versions. These fixtures are synthetic boundary
reproductions, not additional real-game observations or labeled accuracy data.

Concrete failures exercised through the actual functions:

- `pan_speed`: at 10 fps, window `[0.15, 0.2]` used observations at both
  `0.1` and `0.2`, producing a nonzero pan with only one in-window observation.
  The corresponding 50-fps case is `[0.03, 0.04]`. Production-style subtraction
  `4.3 - 4` also admits an earlier observation under the old index loop.
  At 50 fps, `[0.56, 0.58]` omitted the final observation because
  `int(0.58 * 50)` is 28, not 29.
- `players_around`: the same two short windows sampled the earlier excluded
  observation instead of the first valid one. The five-observation stride is
  retained, anchored at the first in-window observation. The end bound is
  inclusive for eligibility; the stride does not force an extra endpoint sample.
- `rebound_ref_handled`: at 50 fps, referee-only contacts from `0.1` through
  `0.58` comprise 25 observations and meet the existing `consecutive / fps >= 0.5`
  condition. The old upper slice omitted `0.58`, leaving 24. Its inner timestamp
  guard prevented early inclusion but could not restore an omitted endpoint.
- `balls_per_frame`: at 10 and 50 fps, a window containing only observation 2
  instead consumed observation 1. A wholly negative window could read a large
  prefix through negative Python slice indexing. An exact observed endpoint,
  including a zero-width window, was omitted by the exclusive upper slice.
- `players_on_screen`: at 10 fps, window `[0.84, 1.04]` rounded its earliest
  lookup to `0.8`, outside the window; the equivalent 50-fps case also fails.
  Its old loop omitted the observation at the upper endpoint even for a
  zero-width window. It now uses existing observations in `[t - before, t]`;
  it does not pad unavailable observations with fabricated empty frames.
- `shooter`: at 10 fps, time `2.06` could read a holder at `2.1`, after the
  shot; the 50-fps case also fails. Reverse iteration now uses only actual
  observations in `[t - SHOOTER_LOOKBACK, t]`, retaining exact stored endpoints.
- `motion`: a requested interval shorter than its existing 0.5-second step
  still read a pair extending past the end. Even a complete nominal step can
  round its first/last observation outside the requested bounds, reproduced
  separately at 10 and 50 fps. Only complete nominal steps and observations
  whose stored timestamps are inside the inclusive window supply evidence.

`frames_between` bisects ordered stored timestamps without an epsilon,
interpolation, or generated observations. Motion retains the original point
lookup grid and rounding, rather than changing interior nearest-frame/tie
behavior; its new guard checks the timestamp of the selected observation.
General `frame_at` behavior is unchanged. This is not a general repair of point
lookups on irregular/sparse documents. No movement normalization, thresholds,
evidence minimums, track identity, jersey/team votes, or downstream statistical
rules were changed.

## Same-input cached replay

The replay loads `586f8ac` modules and current modules separately, supplies
independent deep copies of identical shot/holder inputs, and reads existing
Mitty/Riordan v4 track documents. It blocks socket connections and
`cv2.VideoCapture`. It does not run CLI writers or regenerate any cache.

- Mitty: all 63,040 cached observations, 10 fps, analysis window `[235, 5000]`;
  recompute split from all 229 cached raw shot candidates, yielding 156 shots.
- Riordan: all 59,560 cached observations, 10 fps, analysis window `[615, 5600]`;
  recompute split from all 179 cached raw shot candidates, yielding 165 shots.
- For each game, run the complete `run_v2` cached-holder possession pipeline
  twice per version: once using the identical existing cached split, and once
  using that version's recomputed split. This includes team/contested labeling,
  possession timeline, rebound/turnover/steal decisions, and assists. It does
  not run CLI player attribution, film-based holder refresh, or worker adapters.

For **both** possession comparisons, the complete timeline and event objects
are identical: Mitty 102 timeline segments and 106 events; Riordan 125 segments
and 124 events. There are no added, removed, or changed possession events.
All shot classifications, shooter fields, team assignments, basket votes,
split summary fields, and dropped/fouled counts are identical before/after.

**Changed cached model outputs are not zero:** recomputed shot `stillness`
changes at these five times, in seconds (before -> after):

| Game | Shot time | Stillness before | Stillness after |
| --- | ---: | ---: | ---: |
| Mitty | 327.38 | 0.331 | 0.359 |
| Mitty | 3724.02 | 0.045 | 0.040 |
| Mitty | 4052.61 | 0.522 | 0.536 |
| Mitty | 4635.61 | 0.088 | 0.083 |
| Riordan | 3786.59 | 0.252 | 0.262 |

Those are all differing shot-object fields in the full split comparisons.
No cached file was rewritten to contain them. They are evidence-score changes,
not a demonstrated accuracy gain or loss, and do not cross classification
thresholds on these inputs.

Additionally, each helper was compared on every cached split shot time: exactly
156 windows per helper for Mitty and 165 for Riordan. Counts of differing raw
return values are below. Exact arguments and values are in the JSON report.

| Helper / probe | Mitty differing windows | Riordan differing windows |
| --- | ---: | ---: |
| `pan_speed(t-4, t+1)` | 1 | 0 |
| `players_around(t-8, t+2)` | 2 | 3 |
| `rebound_ref_handled(t+0.3, min(t+8, game_end))` | 0 | 0 |
| `balls_per_frame(t)` | 155 | 162 |
| `players_on_screen(t)` | 9 | 10 |
| `shooter(t)` | 0 | 0 |
| `motion(t-4, t-0.5)` | 5 | 4 |
| `motion(t+2, t+12)` | 5 | 5 |

The pan/player/referee windows in this table are **shot-centered probes**, not
claims that a turnover/rebound decision occurred at each shot. The referee
probe is not additionally bounded by the next shot/first hold; actual bounded
decision behavior is covered by the complete `run_v2` comparisons. Motion-after
probes run for every shot, even where the fouled-shot branch would not call
them. These helper probes are bounded comparisons, not an exhaustive sweep of
all possible windows. Raw 10-fps metrics can change even with aligned bounds:
in particular, the ball average and screen-player median now include the
upper endpoint. Thus unchanged cached classifications do not imply that every
aligned 10-fps evidence value is unchanged.

## Cache preservation and artifacts

SHA-256 was checked before/after for all 55 Mitty and 57 Riordan track-family
files, including cached derivatives/check images, plus shared `ml/games.yaml`:
113 distinct files, all unchanged. The full manifest and exact output diffs
are in `/tmp/aim-evidence-window-replay.json`; the replay script is
`/tmp/aim-evidence-window-replay.py` and its log is
`/tmp/aim-evidence-window-replay.log`. Core input hashes:

```text
Mitty v4.json         0994d981e6b5247ed58ca0a091ec1dafdd02d356071938e4526f3de34d19926a
Mitty shots.json      87638a518785aba60e8e6076ecf157eed3b090b98a4629d846d400b62aec0fa3
Mitty split.json      08d3679a50b225ec9cfcdc7ca0bf26403fcb4cc43ef28323db6540019a6dd328
Mitty holders.json    03f317fe0c7d99495a390d9109629f88ffd4b9f58d790986b3c751abf231ab36
Mitty window.json     53bb50ec1826ec4cead1940bfa46c9a8d92f846253b317ffe5d4adbaa75e271a
Riordan v4.json       cd2f1a8226ae71f7c72329433a1e19937717ff660b23b985a45e829e21504a7c
Riordan shots.json    b68a868a6c10e3af03476fad6dea670aae3b522cae9315952bf3044b3a109372
Riordan split.json    5a06091fc45ee09dc836939f1b44bec51c794f7dc4bf3022744b705ef8c22684
Riordan holders.json  051ab35efe22264309e309569c0774bd6be67f2f5276797b2c6d02e74cd7b95b
Riordan window.json   4a1328665dbdc5a6f6900cdbaa2db5f2287af26cc603f19c055982b0e27b34ae
ml/games.yaml         0f847716dd9e1f84f6928a8badb330e52c081d749f8af49638436af45486bcae
```

## Validation and limits

```sh
PYTHONPATH=ml/tools:worker ml/.venv/bin/python -m unittest \
  test_evidence_windows test_rebounds test_assists test_assist_identity \
  test_holder_video_reader worker.test_timebase worker.test_possession_events -q
git diff --check
```

Final regression-before log: `/tmp/aim-evidence-windows-before-final.log`.
Combined validation log: `/tmp/aim-evidence-windows-validation.log`.
The combined command passes **122 tests**, with no failures or errors;
`git diff --check` also passes.
No film decoding, inference, network access, installs, paid/GPU/training work,
commits, or subdelegation were used. These are existing development caches,
not independent labeled accuracy evidence or an untouched evaluation set.
Supported non-10-fps boundary behavior is tested synthetically at 50 fps;
the cached games are both 10 fps and cannot establish non-10-fps game accuracy.
