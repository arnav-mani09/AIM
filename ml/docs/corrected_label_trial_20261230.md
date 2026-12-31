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
