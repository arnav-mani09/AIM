# Calvin–Hope accuracy-data work — December 28, 2026

This milestone prepares training/development data. It does **not** establish
box-score accuracy, improve a checkpoint, or certify the screen recording as
complete. The existing v4 checkpoint is unchanged. No paid run was launched.

## Work completed

1. Saved and parsed the official play-by-play into 66 distinct made-shot/FT
   references. Expected totals are checked against both score progression and
   the supplied 62–59 box score. Identical same-clock free throws remain separate;
   duplicate mobile descriptions are never counted as additional events.
2. Sampled the first 300 recording seconds every five seconds: 61 full-view
   frames and four scoreboard sheets. Bracketed the next 15 official makes
   after the known skipped first live basket. A score-change bracket is **not**
   proof of a visible rim crossing or an exact event timestamp.
3. Inspected nine-frame context sheets for eight early field goals: reference
   ordinals 2, 3, 6, 9, 10, 13, 15 and 16. Approach/shooting/aftermath context
   exists in those samples. Dense crossing inspection and independent human
   adjudication remain distinct from this model-assisted context inspection.
   Seven early FT references still have scoreboard-only brackets. Fifty later
   scoring references remain unaligned in this opening pass.
4. Prepared **28 original-resolution 2202 × 1242 JPEG frames**, selected across
   both halves, including dribbles, shooting, free throws, baseline angles,
   contested paint action and a loose-ball context. No resizing, speed change,
   detector predictions or inferred labels were used to select/extract them.
5. Ran the frozen v4 detector **once** on those 28 stills locally, with network
   denied and a 120-second wall-time guard. Saved editable detector predictions
   separately from the untouched unlabeled task package.

## Actual v4 draft run

- Completed 28/28 frames in **26.090475 seconds** including setup/inference and
  post-run input checking, excluding earlier video extraction/hash preparation.
- Checkpoint SHA-256:
  `d009e6911b10ba08a027d870f7fee01d1deddbd4d8290b01a7f0ab85ce795660`.
- CPU float32, 960-pixel YOLOX `ValTransform(legacy=False)`, four classes,
  class-aware NMS 0.45; fixed cutoffs ball .20, player .10, referee .35, rim .50.
- Torch reported four intra-op threads and one inter-op thread. OpenCV reported
  **eight threads despite requesting one**, so no overall four-thread limit is
  claimed. The wall-time guard was not approached.
- Saved **336 draft boxes**: 32 ball, 233 player, 50 referee, 21 rim.
  These are prediction counts, **not** confirmed objects or precision/recall.
- Safe checkpoint load used `weights_only=True`; there was no unsafe fallback.
  CPU still-image output is not production GPU/video preprocessing equivalence.
- The original recording, checkpoint, all 28 image hashes, task package, saved
  prediction bytes and run-bound runner source were verified afterward.
- Ball predictions occur in 22/28 frames; this is coverage of model output,
  **not** ball recall, because visible-ball truth has not been annotated.

The run used the first runner revision, preserved privately as `runner-source.py`
with its hash in `run.json`. The checked-in tool subsequently gained stricter
task-URL/time binding and checkpoint-neutral model-version naming, covered by
synthetic tests. **No second real inference pass was run** for that code change.

## Concrete model-development target

The subsequent all-candidate category pass and editable corrections are recorded
in `ml/docs/calvin_hope_candidate_corrections_20261228.md`: 336 decisions,
15 rejected candidates, two class corrections and five unresolved regions.
These remain incomplete model-assisted drafts, not approved training labels.
The next geometry pass is documented in
`ml/docs/calvin_hope_geometry_corrections_20261228.md`: four resized boxes,
two additional duplicate rejections and one missing-player addition, producing
320 editable draft boxes without changing the checkpoint.

The first correction pass now covers all 32 ball candidates: 21 retained
and 11 rejected with explicit reasons. See
`ml/docs/calvin_hope_ball_review_20261228.md` for the source-bound private
ledger and limitations. These are partial model-assisted decisions, not
approved annotations, precision/recall or an improved checkpoint.

Model-assisted inspection of ball/rim overlays at recording **1440 and 1920
seconds** found clear ball detections on orange-uniform regions and the orange
backboard/rim attachment padding. Examples include the large ball rectangle on
an orange torso at 1440 seconds and the orange shorts rectangle at 1920 seconds.
These are inspectable failure examples, not a fully adjudicated confusion matrix.

Prioritize correctly labeled live balls alongside these orange look-alikes as
hard negatives. Do not label every orange object as a ball or raise a threshold
just to hide this failure in one game. Correct *all four classes* on each accepted
training frame, retain earlier training games, and compare on independent
development footage to check for loss of true-ball recall.

Frames with no ball prediction are not automatically misses: the live ball may
be outside the image or occluded. Likewise multiple predictions alone do not
prove all are false. Do not convert the current detector's drafts into truth.

## Private artifacts

Under `ml/data/intake/calvin-hope-recording-20261228/`:

- `official-scoring-reference-v1.json`: reproducible raw reference extraction;
  all recording visibility remains explicitly unreviewed in this base file.
- `opening-alignment.json`: separate first-pass score-change brackets and
  the first skipped live sequence; bound to source and reference hashes.
- `opening-visual-context-v1.json`: eight model-assisted context inspections,
  without invented exact timestamps or human-review claims.
- `opening-review/` and `event-review/`: saved image evidence.
- `annotation-batch-01/`: `manifest.json` and `tasks.json`, no annotations.
- `v4-drafts-01/`: hash-bound run metadata, source snapshot, separate
  `tasks-with-draft-predictions.json`, and ball/rim review overlays.

Full-resolution frames are under
`ml/data/frames/calvin-vs-hope-2025-03-01-recording/`.
They and all local evidence remain gitignored, not uploaded to GitHub or a
labeling service. No changes were made to the live Label Studio project,
`ml/games.yaml`, current datasets, thresholds, model weights or app behavior.

## Reproduce the preparation tools

Commands run from the repository root. Use new destination paths; existing
packages and frame groups are deliberately protected against replacement.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools ml/.venv/bin/python \
  -m unittest test_recording_intake test_scoring_reference \
  test_recording_tasks test_recording_prelabels -v

ml/.venv/bin/python ml/tools/scoring_reference.py /path/to/saved-page.html \
  /new/path/scoring-reference.json --home Calvin --away Hope \
  --home-points 62 --away-points 59

ml/.venv/bin/python ml/tools/recording_tasks.py /path/to/intake.json \
  /new/path/task-package --game-id new-training-recording --seconds 8 12 16
```

Draft inference is optional and never automatic during frame preparation:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
env -i PATH="$PATH" HOME=/nonexistent PYTHONDONTWRITEBYTECODE=1 \
OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 \
VECLIB_MAXIMUM_THREADS=4 ml/.venv/bin/python ml/tools/recording_prelabels.py \
  /path/to/task-package ml/runs/v4/aim_yolox_m.pth /new/path/drafts --seconds 120
```

## Before another paid training run

The subsequent dense visual pass is recorded in
`ml/docs/calvin_hope_dense_event_review_20261228.md`: eight candidate basket
intervals, evidence hashes, an earlier resample for event 2, and explicit
non-ground-truth status. These remain separate from the original scoreboard
brackets and do not silently promote the unreviewed task package into labels.

- Complete/correct boxes rather than submitting the draft predictions as labels.
- Keep all footage, crops and alternate encodes of this game in training/development.
- Independently review label completeness and preserve annotation provenance.
- Extend event visibility alignment; exclude absent live actions and handle replays
  separately. Do not grade full-game totals as if all 66 makes were visible.
- Train on a new snapshot, not an overwritten legacy dataset. Compare frozen
  baseline and candidate using identical verified inputs and separate recall,
  false-positive, point-value, team-credit and player-credit measures.
- Check actual previous Modal billing before selecting another paid experiment.

## Validation

The four intake/reference/task/draft modules pass **18 focused tests**. These
cover same-clock FT multiplicity, mobile duplication, score progression,
explicit unknown video alignment, source/task hashes, exclusive outputs,
stale-source rejection, extraction failure and nonfinite/invalid draft boxes.
The full network-denied ML/worker pipeline passes **937 tests** via
`python3 tools/check_coach_demo.py --suite pipeline`.
Neither test result establishes basketball accuracy. No training, live service,
production threshold change or paid call is hidden inside those checks.
