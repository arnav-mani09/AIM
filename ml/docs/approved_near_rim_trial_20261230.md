# Human-approved near-rim supervision: December 30

## Approval and immutable preparation

The user's “everything was perfect” approves the three complete proposed frames
in `AIM-Calvin-Trine-Near-Rim-3-Frames-Dec30-With-Focus.zip`, SHA-256
`559853cbcac49aa731d0b672d012bc657df1fda95d5dc0eb510d3319bfa35cb4`.
This is scoped to recording times 406.6, 406.7 and 406.8 seconds. It does not
certify unrelated legacy labels or make the exposed Calvin–Trine game a holdout.

Preparation reconstructs the exact approved drafts from the source-bound review
ledger, verifies the delivered original bytes and JPEG overlays against those
drafts, and records a new human approval receipt. Historical partial-review flags
remain unchanged. The first preparation attempt stopped on an absent task ID;
its incomplete receipt is preserved separately and was never exported or trained.
The successful revision assigns three local task IDs before strict export.

The create-only snapshot adds 39 annotations: three balls, 27 players, six
referees and three rims. Training now has **782 images / 8,718 annotations**.
The **44 images / 585 validation annotations** and all inherited images and
annotations remain unchanged, including the five approved referee removals.
All three new images have unique hashes absent from both inherited splits.

Private receipts, export, preparation script and manifested dataset reside at
`ml/data/experiments/calvin-trine-near-rim-approved-20261230/`. These files,
recordings and checkpoints remain ignored, not uploaded to GitHub.

## Predeclared experiment and limits

Run `calvin-trine-v4-near-rim-lr01-seed17-20261230-f` starts from original v4,
SHA-256 `d009e6911b10ba08a027d870f7fee01d1deddbd4d8290b01a7f0ab85ce795660`,
with learning-rate scale 0.1, seed 17, two epochs and batch four. This matches
corrected control E except for the three added training frames. Dataset size
and training order necessarily change; this is not a bitwise paired experiment.

Allow one L4 call, 900 seconds, two CPU cores, 8 GiB, zero retries and one
container, within the existing $5–$10 allowance. The $29 account cap is not a
target. Prelaunch workspace billing reports $0.92045378 metered and $0 billed;
this is not finalized experiment-specific accounting. No other jobs run in
parallel and no production weights or thresholds change.

```sh
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
ml/.venv/bin/python -B -u ml/tools/run_budget_training_smoke.py \
  --name calvin-trine-v4-near-rim-lr01-seed17-20261230-f \
  --dataset ml/data/experiments/calvin-trine-near-rim-approved-20261230/dataset \
  --init-checkpoint ml/runs/v4/aim_yolox_m.pth \
  --learning-rate-scale 0.1 --seed 17 --launch
```

## Evaluation and decision rules

- Use the unchanged fixed-cutoff 44-image development evaluation, with the same
  original validation paths and source hashes as previous comparisons.
- Verify the exported checkpoint and compare against actual v4 initialization,
  then corrected control E. Inspect changed identities, not aggregate AP alone.
- Measure the three newly approved frames separately as training fit. Recheck
  the twelve prior approved training frames; neither population is validation.
- Reuse the immutable eight-second, video-only CPU worker diagnostic around the
  selected free throw. Preserve decoder, tracking, cutoffs and event rules.
  Detector gains do not establish a recovered scoring event or player identity.
- Never infer full-game box-score accuracy, untouched-game generalization or
  production readiness from these exposed stills and one selected short clip.
  Do not automatically promote or deploy the checkpoint.

## Completed training and development evaluation

The single bounded run completed; Modal app `ap-ne0DiohZZbc8a7YdJwsox3`
is stopped with zero tasks. The export contains 606 finite,
architecture-compatible tensors, 101,520,126 bytes, SHA-256
`124cd7ed64be2ba550bc176945990a4071b99c5a3e63e88f999ab02083255419`.
Training reports COCO AP 0.8086178452647083, compared with control E's
0.8064490349128637. That small reused-development AP change is not sufficient
to establish useful improvement.

Fixed-cutoff CPU evaluation on all 44 unchanged images gives:

| Class | Labels | Original v4 matched / unmatched | Corrected E matched / unmatched | New F matched / unmatched |
| --- | ---: | ---: | ---: | ---: |
| Ball | 27 | 21 / 0 | 22 / 1 | 21 / 1 |
| Player | 408 | 382 / 32 | 382 / 34 | 382 / 33 |
| Referee | 108 | 100 / 7 | 101 / 14 | 101 / 14 |
| Rim | 42 | 42 / 0 | 42 / 0 | 42 / 0 |

The comparator verifies actual v4 initialization, both exported checkpoints,
training inputs, equal seeded hyperparameters and source-bound evaluations.
It verifies the three-image / 39-annotation addition while preserving inherited
COCO records. Validation labels and source bytes are unchanged. Unmatched means
unmatched to these annotations, not an independently proven false positive.

Visual inspection of all changed annotation matches found:

- Ball annotation 129, image 813: a visible ball held near the player's waist
  loses its match. E emitted a matching box at approximately 0.216; F has no
  emitted ball box nearby at the unchanged 0.20 cutoff. No cutoff was lowered
  to recover this result.
- Player annotation 473 gains a match, while annotation 373 loses one. Both
  arms still detect the people. The changed full-body/partial-body geometry
  changes annotation IoU agreement; these are not evidence of a newly found
  or completely lost person.
- Referee and rim matched identities are unchanged, not just their counts.

## Training fit: no recovery of the target objects

The three approved near-rim frames are evaluated independently from the
44-image development population, using unchanged cutoffs and IoU matching:

| Class | Labels | v4 matches | E matches | F matches |
| --- | ---: | ---: | ---: | ---: |
| Ball | 3 | 2 | 2 | 2 |
| Player | 27 | 27 | 27 | 27 |
| Referee | 6 | 6 | 6 | 6 |
| Rim | 3 | 1 | 1 | 1 |

F still misses the approved blurred transit ball at 406.7 seconds and the
approved rim boxes at 406.7/406.8. F also emits one additional unmatched ball
box on frame 406.6. These training-fit results are not independent accuracy.
They show this short, low-rate fine-tune did not learn the desired corrections
sufficiently; adding approved examples alone did not solve the failure.

On the twelve earlier approved training frames, F matches ball 9/10, players
75/79, referees 12/15 and rims 6/8. E had 9/10, 74/79, 12/15 and 6/8,
respectively. F has one unmatched rim there. These are exposure diagnostics,
not a generalization or end-to-end success claim.

## Real-video event replay: still fails

The same immutable, video-only eight-second clip was passed through the actual
worker CPU preprocessing, 10-FPS detector, batch-two ByteTrack and unchanged
shot adapter. It completed in 97.92 seconds. Previous v4/E outputs are reused
only after verifying their complete frozen source inventories.

F again produces one raw attempt at clip time 3.5 with `made: false`, evidence
zero, then publishes **zero events**, dropping that attempt as `dead_ball`.
The official free-throw context was not supplied to inference or extraction.
The two existing bottlenecks remain:

1. The pre-shot median strong-player count is three, below the unchanged
   minimum of five, because a genuine broadcaster close-up precedes the shot.
2. The worker loses the rim at clip times 3.7–3.9 despite retaining ball
   detections. The main attempt path skips that transit interval and resumes
   with the ball already sideways below the basket.

The source-verified cached trace reproduces all original raw outputs before
reporting those gates. No temporal rules, thresholds, reference scores or
player identities were changed to force the known result. This is one exposed
short sequence, not a full-game accuracy measurement. Fixing camera-aware event
handling requires positive, negative and camera-cut controls, not simply
lowering the player minimum or assuming missing-rim trajectories were makes.

## Decision, verification and cost

**Do not promote F.** It does not recover the target ball/rim failures or the
scoring event, and loses one ball validation match relative to E. Production
weights and extraction behavior remain unchanged. Do not spend the remaining
allowance on another blind learning-rate sweep.

All 245 focused offline review/export, make-rule, trainer, warm-start,
fixed-evaluation and comparison tests pass with network denied. Paid training
was the only remote compute job. Workspace metered cost moved from
$0.92045378 to $0.96045378, with zero billed at the saved post-run snapshot.
The $0.04 difference is a workspace snapshot change, not final per-run billing.

Private evidence includes `controlled-comparison.json`,
`checkpoint-validation.json`, `three-training-fit-*`,
`twelve-training-fit-candidate_f`, `free-throw-eight-second-slice`,
`scoring-failure-trace.json`, visual-review crops and `regression.log` in the
experiment directory. No real footage, weights or annotations are committed.

## Next supervised step: eight varied frames, not another blind run

Prepared an unapproved eight-frame review packet from four different exposed
sequences at recording times 225.5/226.0, 325.5/326.5, 489.5/490.0 and
764.5/765.0. It uses existing source-hashed context stills without re-decoding
the recording. An exact-image duplicate at 326.0 was rejected during preparation
because it is already in the approved training set; the revised selection uses
325.5 instead. The incomplete preparation remains separate.

One bounded, network-denied v4 CPU pass supplies draft boxes. Native-source
inspection proposes removal of six spectator-as-player boxes, one duplicate
player box on a striped official, and one rim-as-ball box. It adds one missed
visible ball and three missing rims, and tightens one existing rim region.
These are **assistant proposals awaiting human review**, not completed labels.
No frames from this packet were added to the successful training snapshot or
used in the paid run. All eight image hashes are absent from that training set.

The preferred download is
`ml/data/experiments/calvin-trine-near-rim-approved-20261230/AIM-8-Varied-Frames-Dec30.zip`,
9,158,418 bytes, SHA-256
`2a97a6267295e572e38464b0dd2362a018924ad3b5f6eb62667e59e602aa1f38`.
All 28 members pass CRC checks. It preserves the underlying ordinary-image
download byte-for-byte and adds eight native-pixel source-versus-draft focus
images, instructions and a source binding. The representative ball/rim focus
was visually inspected. Use `START-HERE-FIRST.txt`, then review **all full
frames** in `02-boxes` against `01-originals`; focus crops alone are insufficient.
Checkmark correct frames, mark corrections or uncertainty, and return the
images. Do not guess hidden balls or treat spectators as players.

This requests better varied-scale supervision and genuine hard-negative
examples rather than repeatedly exposing the same three adjacent frames.
It still does not replace the needed broadcast/camera-cut event controls or
establish full-game box-score accuracy. No new film or spending approval is
required to review it.

Final verification recomputes all three source-bound development evaluations
and all four new training-fit reports, verifies both dataset snapshots and the
video replay artifact inventory, and checks the 28-member pending review ZIP.
The private `final-verification.json` binds these receipts. The unrelated
frontend-generated `next-env.d.ts` change remains unstaged and untouched.
