# Corrected-label controlled trial: December 30

## Predeclared experiment

Run `calvin-trine-v4-corrected-seed17-20261230-d` tests only the five
user-approved duplicate referee removals documented in
`approved_referee_label_corrections_20261230.md`. Initialize from original v4,
use seed 17 and learning-rate scale 1.0, matching the preceding seed-17 control.
Use the verified corrected snapshot with 779 training images, 8,679 training
annotations and unchanged 44-image development validation. No other labels,
class thresholds, training settings or production weights change.

One L4 call is bounded to two epochs, batch four, 900 seconds, two CPU cores,
8 GiB memory, zero retries and one container. This is within the previously
approved $5–$10 experimental allowance; the $29 account cap is not a spending
target. The saved prelaunch workspace billing summary reports $0.82045378
metered and zero billed. This is a point-in-time workspace total, not finalized
per-job accounting.

## Evaluation and decision rules

Evaluate the exported checkpoint on all 44 unchanged development-validation
images using the existing fixed-cutoff CPU protocol and original validation
paths, retaining compatibility with the source-bound v4 and control manifests.
Verify checkpoint, input and evaluation hashes before comparison. Compare each
candidate against its actual v4 initialization, then inspect the corrected run
against the seed-matched previous control. Report matches and unmatched boxes
per class; inspect changed annotation identities rather than aggregate AP alone.

The reused validation set is not an untouched holdout. Unmatched predictions
are not automatically false objects. A single seeded pair does not establish
run-to-run variance, generalization, event accuracy or box-score accuracy.
Any training-frame diagnostics are explicitly training fit, not validation.
No checkpoint is automatically promoted or deployed.

## Launch

```sh
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
ml/.venv/bin/python -B -u ml/tools/run_budget_training_smoke.py \
  --name calvin-trine-v4-corrected-seed17-20261230-d \
  --dataset ml/data/experiments/calvin-trine-corrected-20261230/dataset \
  --init-checkpoint ml/runs/v4/aim_yolox_m.pth \
  --learning-rate-scale 1.0 --seed 17 --launch
```

Private images, labels, training outputs and billing receipts remain ignored.
Outcomes will be appended after the bounded experiment and verification.

## Completed scale-1 trial

The bounded call completed both epochs and downloaded its artifacts. The export
has 606 finite architecture-compatible tensors and SHA-256
`ef242d5fd11a4a6ef994dde16b9797f4c737d31d9c7c4e88f18afc681af5ebe5`.
Consumed dataset hashes match the launch snapshot and remote summary. Both
source-bound evaluation inventories verify, all 44 development images were
processed, and metrics recomputed from saved predictions match the reports.

| Class | Labels | Original v4 matches / unmatched | Previous seed-17 control | Corrected scale-1 trial |
| --- | --- | --- | --- | --- |
| Ball | 27 | 21 / 0 | 25 / 1 | 20 / 1 |
| Player | 408 | 382 / 32 | 385 / 54 | 388 / 64 |
| Referee | 108 | 100 / 7 | 102 / 28 | 104 / 46 |
| Rim | 42 | 42 / 0 | 42 / 0 | 42 / 0 |

The corrected trial loses five ball annotation matches versus the matched
control and gains none; player matches gain six and lose three; referee matches
gain two and lose none. Native crops confirm that two lost ball examples are
visible player-controlled balls. Three high-confidence unmatched referee
examples enclose two maroon-uniform basketball players and a nonuniformed
sideline adult. These establish real class mistakes in selected examples, not
an adjudication of every unmatched prediction. Training COCO AP is
`0.7785189077828154`. **Reject this checkpoint for production promotion.**

On the four corrected training frames only, both models match 2/3 ball,
35/36 player, 6/6 referee and 8/8 rim annotations. Unmatched player predictions
drop from one to zero and unmatched referee predictions from four to three.
This limited training-fit signal does not offset the development regression or
prove that label correction caused the run-to-run differences.

The controlled comparison verifies that the sole changed consumed file is the
training COCO annotation file: precisely the five approved annotations were
removed, every remaining annotation is equal, and initialization, requested
seed, LR, epochs and resource limits match. A single seeded pair is still not
a bit-deterministic CUDA experiment. Do not reverse approved label corrections
to chase this development result.

Private reproducible evidence in `calvin-trine-corrected-20261230/`:
`label-only-controlled-comparison.json`, `corrected-checkpoint-validation.json`,
`corrected-four-frame-training-fit/`, `corrected-validation-error-review/`, and
the corresponding `compare_corrected_trial.py`,
`compare_corrected_training_fit.py`, `review_corrected_validation_changes.py`.
Run private scripts from the repository root with `PYTHONPATH=.:ml/tools` and
the existing ML environment; output directories are create-only.

The post-call billing snapshot reports $0.85045378 metered and zero billed.
The $0.03 workspace snapshot increase is not a finalized isolated job charge.
All 245 focused offline data/training/evaluation regression tests pass.

## Predeclared corrected scale-0.1 follow-up

One additional run, `calvin-trine-v4-corrected-lr01-seed17-20261230-e`, tests
the already-used conservative learning-rate multiplier 0.1 on the same corrected
snapshot, from original v4 and seed 17. This completes the requested-settings
comparison with the previous uncorrected 0.1/seed-17 trial while testing smaller
updates after scale 1 regressed. All other limits and evaluation cutoffs remain
unchanged. This is a development experiment, not an untouched confirmation test.
No additional LR search or threshold fitting is predeclared. Keep original
production v4 unchanged unless independent evidence supports a later release.

## Bounded worker-preprocessing diagnostic plan

Separately check the actual worker CPU preprocessing on the predetermined eight
lowest validation IDs (802, 803, 804, 805, 806, 807, 809, 810), using original v4
and the corrected scale-0.1 checkpoint. Reuse each source-verified reference
evaluation's predictions, run one additional worker-preprocessed inference per
image/model, and apply the same fixed cutoffs, class-aware NMS .45 and IoU .5.
Limit this new diagnostic to 16 CPU still-image inferences and 120 seconds,
network-denied, requesting four Torch threads. Record actual OpenCV thread
reporting rather than claiming a total four-thread cap.

This is a newly scoped December 30 diagnostic, not a resumption or repetition
claim about the unexecuted historical November parity budget. It makes no
production preprocessing change. Decoder scaling, video timing, CUDA FP16,
batching and tracking remain outside the experiment. The full source-bound
reference evaluations must still verify before and after execution.

## Completed conservative follow-up and preprocessing check

The scale-0.1 call completed both epochs and artifact download. Its checkpoint
passes the same 606-tensor finite/architecture checks, with SHA-256
`17abd949d1af8c7c73f1204fd22aab0e41ef61fa531617950532f7e1725ea0bc`.
Training COCO AP is `0.8064490349128637`. The remote consumed-input record,
prepared snapshot and local manifest-aware preflight agree exactly.

| Class | Labels | Previous scale-0.1 trial matches / unmatched | Corrected scale-0.1 trial |
| --- | --- | --- | --- |
| Ball | 27 | 22 / 1 | 22 / 1 |
| Player | 408 | 383 / 30 | 382 / 34 |
| Referee | 108 | 101 / 15 | 101 / 14 |
| Rim | 42 | 42 / 0 | 42 / 0 |

Ball and referee matched annotation identities are unchanged. Player matches
gain one and lose two. One inspected unmatched referee is a real striped
official, demonstrating a legacy omission; two other inspected examples are
non-striped sideline adults whose roles remain unconfirmed. The reduction of
one unmatched referee is not an independently measured precision gain.
**No clear overall improvement is established; do not promote either corrected
checkpoint.** Preserve corrected labels, both candidates, original production
v4 and all historical evidence. No more paid variants are launched here.

On the four corrected training images, the lower-rate pair both match 2/3 ball,
34/36 player, 6/6 referee and 8/8 rim labels. Unmatched referee predictions fall
from five to four; all other unmatched counts are unchanged. On the twelve
human-reviewed Calvin–Trine training images, original v4 versus corrected
scale 0.1 matches are ball 8→9/10, player 74→74/79, referee 9→12/15, rim
6→6/8. These are training fit, not independent accuracy. The player-unmatched
count on those twelve rises from six to seven.

The new eight-still preprocessing diagnostic completed all 16 requested CPU
inferences in 19.05 seconds. For each model, worker and reference preprocessing
produce identical matched annotation identities and counts at fixed cutoffs.
All 101 original-v4 and 102 corrected-candidate above-cutoff predictions pair
geometrically; there are no unmatched predictions between preprocessing arms.
They are not numerically identical: maximum paired score changes are .02606
and .03773, and maximum box-coordinate changes are .66089 and 1.08912 pixels,
respectively. This small sample does not explain the candidate regression or
establish equivalence for CUDA, FP16, video decoding, batching or tracking.

All three near-rim stills were also checked with each corrected checkpoint,
using the existing source-bound drafting tool. Neither emits the blurred
net-transit ball at recording 406.7 seconds at unchanged cutoffs. The scale-1
candidate additionally emits a second ball near the basket at 406.8; it is not
treated as ground truth. Preserve the successful 406.6/406.8 neighboring-ball
controls. These selected-frame diagnostics do not prove a missed event.

Both paid apps are stopped with zero tasks. The latest saved workspace snapshot
reports $0.92045378 metered and zero billed, versus $0.82045378 before these two
calls. The $0.10 snapshot increase includes workspace accounting and is not a
finalized per-job charge. No production worker, thresholds or weights changed.

## Next focused label packet

The new private download is
`calvin-trine-corrected-20261230/AIM-Calvin-Trine-Near-Rim-3-Frames-Dec30.zip`
under `ml/data/experiments/`. It contains three unchanged original JPEGs,
three full-frame draft-overlay viewing copies, a plain-text guide and a source
binding. All eight ZIP members pass CRC validation. SHA-256:
`ac329c10404de3b213ff3001a3b78f8b427061965a48e75ea6dd2294c3977be1`.

Frames 000/001/002 correspond to recording 406.6/406.7/406.8 seconds. Review the
orange ball and cyan rim boxes carefully, especially the blurred ball below
the rim in frame 001, then check the complete frames for missed or duplicate
people and approximate boundaries. Mark corrections in Preview or reply by
frame/box ID. Say uncertain where needed rather than guessing hidden extent.
These are separate from the already approved twelve frames. The new packet
has no human approval, adds no labels to training and needs no more footage.

## Bounded detector-to-shot slice plan

To distinguish a missing single-frame detection from an actual missed basket,
prepare one eight-second video-only diagnostic slice at requested recording
seconds 403–411. Verify the authorized source hash before extraction; never
modify the original. Use lossless local video, 10-FPS sampling, actual worker
CPU detection/ByteTrack and the actual shot adapter with possession disabled.
Compare original v4 with the corrected scale-0.1 model on the same slice.
Cap the entire diagnostic at 240 seconds and 80 frames per model, with no
network or paid GPU calls. Bind clip, sources, checkpoints and outputs.

Keep the official reference outside inference: first-half 17:20 Calvin free
throw, `table-8-row-26`, is comparison context only, not a supplied model call.
The known selected scoring example, short context and reset tracking cannot
establish full-game totals, foul/rebound/turnover performance, player attribution
or independent holdout accuracy. Do not change thresholds to make it pass.

## Completed real-video slice and failure trace

The diagnostic completed in 195.82 seconds. The original 21.4-GB recording
matched its frozen authorization/intake SHA-256 before extraction, and its
inode, size and modification time were unchanged afterward. The new eight-second
lossless local clip has exactly 80 video frames at 10 FPS and no audio. Actual
worker decoding, 1080-height scaling, CPU preprocessing, ByteTrack and shot
extraction processed all 80 frames for both models; no official event or player
identity was supplied to inference.

Both original v4 and the corrected scale-0.1 candidate find one raw attempt at
clip time 3.5, call it a miss with evidence zero, then drop it as `dead_ball`.
Neither publishes a shot event. Official comparison context is the made Calvin
free throw by Owen Varnado, jersey 03, at first-half 17:20. This **selected clip
fails the desired made-free-throw output**, but it is not a full-game test or a
proof that a full-context replay must produce the same result.

An instrumented replay over the saved tracks reproduces the original raw-shot
documents exactly without new model inference. It exposes two separate issues:

- The pre-shot player-count median is three for both models, below the existing
  minimum of five. Native source inspection confirms a broadcast close-up of
  the shooter before switching wide. At attempt time and the following transit
  frames, nine tracked players meet the gate's score cutoff. A broadcast
  close-up is not evidence of a dead ball; short context and tracker reset are
  additional limitations of this slice. Do not simply lower `MIN_PLAYERS` to
  make this example pass.
- Both models lose rim detections at clip times 3.7–3.9, despite continuing ball
  detections. The main shot path jumps from 3.6 directly to 4.0, when the ball
  is already left of the rim. Its first below-net sample is too far sideways
  for the existing make criteria. The main pass requires a current rim for
  path accumulation, whereas the rescue pass has an existing short rim hold.
  Predicted rim boxes also include substantial net extent; the new three-frame
  packet asks for coherent geometry review rather than silently treating those
  proposals as approved labels.

This establishes concrete detector/temporal/filter failure traces on an exposed
development example, not a validated production fix. No rule, threshold, event
label or box score was edited to force the official result. A later event-logic
change needs positive and negative sequences, camera-cut/occlusion controls,
source-bound cached-game replays and independent event labels. Full-game votes,
identity attribution, two-versus-three classification and rebound/foul/turnover
accuracy remain unmeasured here.

Private evidence: `free-throw-eight-second-slice/` and
`free-throw-slice-failure-analysis/` under the corrected experiment directory;
the immutable scripts are `run_free_throw_slice.py` and
`analyze_free_throw_slice.py`. The next step is targeted rim/ball supervision
and broadcast-aware event validation, not more blind learning-rate trials.

### Easier focus download

The preferred new download is
`AIM-Calvin-Trine-Near-Rim-3-Frames-Dec30-With-Focus.zip` in the corrected
experiment directory. It preserves all eight original archive members exactly
and adds a native-resolution source-versus-draft basket sheet, focused notes
and a source binding. All eleven members pass CRC checks. SHA-256:
`559853cbcac49aa731d0b672d012bc657df1fda95d5dc0eb510d3319bfa35cb4`.
The focus sheet was visually inspected. It does not resize the source crops,
resolve ambiguous boundaries automatically or replace whole-frame review.

## Final milestone verification

All five complete reference/candidate development evaluations still pass their
current source inventories and recomputed-metric gates. Both new paired
comparisons reproduce from saved predictions, checkpoints and training inputs.
The corrected dataset, three training-fit diagnostics, worker-preprocessing
diagnostic, video-slice manifest/output inventory, failure-analysis sources and
native assets, and eleven-member focus ZIP verify without modification. The
fresh focused offline regression run again passes all 245 tests.

`final-verification.json` in the private corrected experiment directory binds
the receipts. Model weights, recordings, frames, annotations, raw predictions
and review packages remain ignored; GitHub receives experiment documentation,
not private footage or 100-MB weight files. The unrelated frontend-generated
file is not part of this milestone. Production behavior remains unchanged.
