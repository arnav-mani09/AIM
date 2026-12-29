# Calvin–Hope recording intake — December 28, 2026

Follow-up: `ml/docs/calvin_hope_accuracy_data_progress_20261228.md` records the
opening alignment pass, 28-frame annotation batch and bounded local v4 drafts.

## Status

Training/development intake, not an untouched test or a measured model gain.
The user reports that the broadcaster knew the project and authorized training.
This is a user-attested permission record; no separate written license was inspected.
No paid inference or training was started for this recording.

Original: 11,067,506,356 bytes, 2817.483333 seconds (46:57.48), H.264,
2202 × 1242, nominal 60 FPS, approximately 59.968 average FPS. ffprobe lists
one video stream and no audio. Metadata alone does not establish unique-frame
rate, constant cadence, decode completeness, or basketball coverage.

SHA-256: `be95738929682cb990539c644dbb536261e6fb92e6fdf6b7466b006133cbb73a`.
The original was read, not transcoded in place or modified.

Local artifacts are gitignored under
`ml/data/intake/calvin-hope-recording-20261228/`: `intake.json`, 27 wide-view
samples, three coverage sheets, 30 clock crops and two timing sheets.
These are inspection samples, not detector labels or complete event truth.

## Confirmed observations

Times below are recording seconds, not game time or original broadcast time.
Clock and scoreboard readings were manually inspected from decoded stills.

| Recording time | Observed clock / score (Calvin–Hope) | Interpretation |
| --- | --- | --- |
| 0 | First half 20:00, 0–0; tipoff | Beginning is represented |
| 5, 10, 15, 20 | 19:57, 19:47, 19:37, 19:27; 0–0 | Consistent with 2× during this short running-clock stretch |
| 21, 22 | 19:25, 0–0 then 18:48, 2–0 | Score-changing clock discontinuity within this one-second recording bracket; 37 game-seconds advance |
| 25 | 18:42, 2–0 | Across recording 20–25 the clock advances 45 seconds, not the 10 expected from uninterrupted 2× live play |
| 30 | 18:35, 4–0 | Early scoring requires frame-level audit; do not invent missing baskets |
| 470, 475, 480 | 11:40, 11:30, 11:20; 15–17 then 15–19 | Another local 2× running-clock stretch |
| 720 | Black frame | Not a usable training negative or evidence of zero activity |
| 840 | First half 05:47, 21–29; buffering spinner | Decode succeeds but broadcast is not clean continuous evidence |
| 1080 | Outdoor athletics footage | Non-basketball broadcast insert; boundaries not yet determined |
| 1200 | Second half 17:39, 32–44 | Both halves represented, not proof of complete coverage |
| 2160 | Second half 03:13, 56–56; buffering spinner | Further interrupted footage |
| 2760 | Second half 01.4, 62–59 | Final-score target appears before file end |
| 2810 | Second half 01.8, 62–59; different angle | Nonmonotonic end sequence: replay/coverage discontinuity; never count again as live scoring |

The user-provided screenshots give Calvin 62, Hope 59. The sampled video agrees
with that score and the home court/team colors. The retrieved official page
identifies March 1, 2025 and matches the totals and early event sequence.
This supports that game identity; the screen recording itself has no independently
verified original YouTube video ID.

## Official scoring reference and first confirmed discontinuity

The official box-score/play-by-play HTML was retrieved successfully from
`https://calvinknights.com/sports/mens-basketball/stats/2024-25/hope-college/boxscore/8172`
and preserved locally. Its scoring rows were parsed once each, excluding the
page's duplicate mobile descriptions. The local `official-scoring-reference.json`
contains **66 scoring events**, with no model predictions involved:

- Calvin: 32 first-half points + 30 second-half points = 62.
- Hope: 41 first-half points + 18 second-half points = 59.
- Totals and the 66 makes agree with the supplied screenshots: 20 + 17 Calvin
  made field goals/free throws and 23 + 6 Hope made field goals/free throws.

Ten-Hz clock crops narrow the first discontinuity to approximately recording
21.3–21.4 seconds: first-half 19:24 at 0–0 changes to 18:50 at 2–0.
Official play-by-play places Uchenna Egekeze's first made layup at 19:03.
That live sequence is skipped in the observed jump. Whether a later replay
contains usable visual evidence of the basket has not been reviewed.
Do not train the model to invent the absent live make from the scoreboard.
The exact source-frame cut boundary remains unmeasured; ten-Hz crops are not
a frame-exhaustive audit.

The remaining 65 scoring references retain `recording_visibility=not_reviewed`
and no recording timestamp. They are alignment targets, not 65 verified visible
baskets. The first event has an explicit skipped-live-sequence note, not an
invented timestamp. The raw HTML hash is bound into the local JSON.

## Timing policy

Do **not** multiply every recording timestamp by two and treat it as game time.
The reported speed is locally supported, but stalls, cuts, stopped game clocks,
replays, and possible seeks prevent a single global game-clock mapping.
Do not estimate the number of missing baskets from a clock jump or total-score
discrepancy. Confirm event visibility individually.

Two silent normalized candidate clips use original recording intervals `[5,20)`
and `[470,480)`. Each uses `setpts=2*(PTS-STARTPTS),fps=30,scale=1280:-2`,
without frame interpolation. Their expected output durations are approximately
30 and 20 seconds. ffprobe verified exactly those durations, 1280 × 722,
30 FPS and video-only streams. Re-encoding cannot restore missing visual information.
They are preparation examples, not yet verified complete event labels.

For these local clips only, source recording time is
`clip_time / 2 + source_start`. This maps back to the recording, not directly to
game clock. Retain original coordinates/resolution separately when annotating.

## Box-score targets transcribed from supplied screenshots

| Team | FG | 3PT | FT | ORB | DRB | REB | AST | TO | BLK | STL | PTS |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Calvin | 20/46 | 5/16 | 17/22 | 6 | 30 | 36 | 12 | 14 | 2 | 6 | 62 |
| Hope | 23/60 | 7/23 | 6/11 | 10 | 22 | 32 | 13 | 8 | 2 | 7 | 59 |

Arithmetic controls: `2*FGM + 3PM + FTM` equals each final score; ORB + DRB
equals each rebound total. These totals include team credits where shown and
must not all be assigned to players. They are aggregate reference targets,
not frame-level labels. Assists/steals remain outside current published claims.

## Remaining work, in order

1. Extend the first confirmed score-changing discontinuity audit to subsequent
   official scoring events; mark visible, partial, skipped and replay-only
   evidence without consulting model predictions.
2. Delimit black, buffering, replay and non-game intervals. Sparse samples only
   locate problems; they do not give safe interval endpoints.
3. Align the remaining official scoring references with visible scoring
   events. Preserve unmatched events as coverage unknown.
4. Annotate a small, diverse set of ball/player/rim boxes and negative examples
   from clean live-play intervals; keep all this game's frames in development.
5. Run the frozen baseline on those same verified intervals before selecting
   a targeted training hypothesis. Compare event recall, false positives,
   2/3 availability, team credit and player credit separately.

## Reusable intake tool

`ml/tools/recording_intake.py` inventories a local video, hashes it, extracts
bounded silent samples into a new directory and records incomplete attempts.
It refuses to overwrite an existing directory. It does not download, upload,
infer, label, train, normalize speed or certify coverage.

```sh
PYTHONPATH=ml/tools ml/.venv/bin/python -m unittest test_recording_intake -v
ml/.venv/bin/python ml/tools/recording_intake.py /path/to/source.mov \
  ml/data/intake/new-recording --samples 24 --reported-speed 2 \
  --permission-note 'Broadcaster training permission reported by user'
```

Validation: four offline unit tests pass, including non-overwrite protection,
source preservation, bounded sampling and incomplete-extraction handling.
A real ffmpeg/ffprobe smoke on a one-second synthetic test pattern produced
two silent samples and the expected manifest. No real-film inference was used.
