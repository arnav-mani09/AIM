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
