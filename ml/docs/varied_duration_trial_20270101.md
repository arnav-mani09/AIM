# Controlled training-duration trial — January 1, 2027

## Motivation, registered before launch

The two-epoch varied-label trial G learned both user-circled players and improved
some detector matches, but still misses an approved training rim and fails the
known free-throw worker diagnostic. A nominal 20-FPS ablation reused a clip already
downsampled to 10 FPS and is explicitly invalidated as a denser-source test. A
native-source replacement is in progress. No sampling conclusion motivates H;
the duration hypothesis follows the observed training-fit failures independently.

The existing trainer config uses one warmup epoch and one final no-augmentation
epoch for a two-epoch run. Test whether a longer schedule helps learn the corrected
labels without regressing the fixed development set. This is **one** duration
experiment, not a hyperparameter sweep or a commitment to spend the account cap.

## Treatment and bounds

- H: `calvin-trine-v4-varied-6epoch-lr01-seed17-20270101-h`.
- Same verified 790-image / 8,788-annotation training snapshot as G; validation
  stays 44 images / 585 annotations, byte-identical. No new or pseudo labels.
- Same original v4 initialization, optimizer not resumed, seed 17, LR scale 0.1,
  batch four, augmentation configuration, class mapping and input resolution.
- **Six epochs rather than two.** Warmup/final no-augmentation epochs remain one
  each. The duration-derived cosine schedule and evaluation interval necessarily
  change with the epoch count; do not describe the treatment as isolated exposure
  repetitions at identical per-step learning rates.
- One L4, 900-second function timeout, two CPU cores, 8 GiB, zero retries and one
  container. No concurrent paid experiment. Existing $5–$10 experimental allowance
  applies; the $29 account limit is not a spending target.
- A private adapter changes the bounded runner's epoch constant to six, preserving
  its source-bound preflight, create-only snapshot, warm-start inspection, timeout,
  cancellation, fetch and receipt logic. Production trainer/worker code is unchanged.

```sh
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
PYTHONPATH=ml/tools:. ml/.venv/bin/python -B -u \
  ml/data/experiments/calvin-trine-varied-approved-20270101/run_duration_trial.py \
  --name calvin-trine-v4-varied-6epoch-lr01-seed17-20270101-h \
  --dataset ml/data/experiments/calvin-trine-varied-approved-20270101/dataset \
  --init-checkpoint ml/runs/v4/aim_yolox_m.pth \
  --learning-rate-scale 0.1 --seed 17 --launch
```

## Evaluation gates

Use the same source-bound 44-image fixed-cutoff evaluation as G and actual v4;
verify dataset equality and settings, including all non-duration resource fields.
Inspect individual changed annotations and unmatched predictions. Recheck the
eight new approved frames as training fit, not validation. If detector behavior
warrants it, replay the unchanged 10-FPS worker diagnostic, without official
labels supplied to inference. No production threshold, gate or checkpoint changes
automatically, and no full-game box-score accuracy is inferred.

Before further paid trials, diagnose this result rather than running an open-ended
sweep. Keep images, labels, weights and account receipts private. Record results
and the promotion decision after execution.
