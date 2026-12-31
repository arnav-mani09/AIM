# Conservative fine-tuning follow-up: December 30

The first two-epoch warm-start candidate was rejected after a fresh paired
development evaluation showed player/referee confusion and no net gain in ball
annotation recall. Production v4 weights and confidence thresholds remain intact.

## Hypothesis and bounds

One follow-up tests a tenfold smaller base learning rate (`0.1` multiplier),
starting again from the original v4 checkpoint, not the rejected candidate.
This is a conservative update-size hypothesis, not a demonstrated diagnosis.
The dataset remains the same 779 training images and 44 development-validation
images. No unapproved draft labels enter this experiment.

The original run was unseeded. This follow-up uses seed 17 to record an explicit
seed; changing both seed and learning rate means it is **not a single-factor
ablation**. A seed also does not promise bit-identical CUDA execution.

The bounded launcher still requests one L4, two epochs, batch four, 900 seconds,
two CPU cores, 8 GiB memory, zero retries and one container maximum. This remains
within the user's initial $5–$10 experiment allowance, not the account's $29 cap.
No automatic promotion, production replacement or deployment is authorized here.

## Controls and verification

`run_budget_training_smoke.py` accepts optional `--learning-rate-scale` and
`--seed`. Both validate before snapshot creation or cloud initialization. The
remote trainer validates again before copying inputs or removing an output.
Scales must be finite in `(0, 1]`; seeds must be integers in `[0, 2**32)`.
Booleans, nonfinite values and invalid numeric types reject at the remote boundary.

Defaults preserve byte-identical experiment generation and previous spawn
arguments. The generated experiment scales YOLOX's `basic_lr_per_img`; the
optimizer and schedule still restart. Run summaries record the scale, seed and
SHA-256 of the exact generated experiment source. Launcher receipts record the
requested controls before launch. These are input records, not accuracy claims.

Before changing trainer source, the first trial's trainer and launcher were copied
to a private evidence directory. Its old evaluation manifests retain their
original hashes; they must not be rewritten to match changed source. New paired
evaluations must bind the current source and recheck both original and candidate.

Offline synthetic checks cover invalid values before side effects, unchanged
defaults, generated attribute values, exact remote summary binding, forwarding,
resource bounds and existing warm-start/data contracts: **103 tests pass**.

Planned command (requires the explicit paid switch):

```sh
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
  ml/.venv/bin/python -B -u ml/tools/run_budget_training_smoke.py \
  --name calvin-trine-v4-lr01-seed17-20261230-b \
  --dataset ml/data/experiments/calvin-trine-merged-20261230/dataset \
  --init-checkpoint ml/runs/v4/aim_yolox_m.pth \
  --learning-rate-scale 0.1 --seed 17 --launch
```

Menlo remains reused development/checkpoint-selection material, not an untouched
holdout. Detector agreement cannot establish jersey attribution, scoring,
rebounds, turnovers, fouls or complete end-to-end box-score accuracy.

## Reusable comparison gate

`ml/tools/compare_detector_trials.py` compares two complete local detector
evaluations and a downloaded warm-start run. It verifies original file hashes,
matches protocols, dependencies, runtimes and source inventories, recomputes
metrics from the saved predictions, and requires both the initialization hash
and candidate weights to match the training run. Validation annotation bytes
must also match the trainer's consumed-input record. Partial, stale or mismatched
runs reject instead of producing a comparison. The output is create-only and
hash-binds its result, manifest, prediction, training-summary and comparator files.

The tool never promotes weights. Unmatched boxes still require visual review;
legacy label omissions are not proven hallucinations. Aggregate ties can hide
which individual annotations were gained or lost. Eight synthetic comparison
tests cover valid pairs, missing class denominators, partial/failed runs, stale
sources, changed predictions/metrics, mismatched metadata and wrong training
inputs/checkpoints. The combined focused training/data/evaluation suite passes
**245 tests**, with network denied.

## Seed-matched control, specified before fixed-cutoff results

The `0.1`-scale/seed-17 run completed both epochs and artifact download. Its
reported training validation COCO AP is `0.8107454449267463`; the fresh CPU
fixed-cutoff comparison is still pending at this planning checkpoint. No
production promotion follows from that AP.

One additional bounded control uses **the same seed 17 and original scale 1.0**,
starting from the same v4 checkpoint and the same dataset. All other requested
settings and resource bounds stay identical. This separates the intended
learning-rate treatment from the explicit seed change relative to the first,
unseeded trial. A single seed pair still does not measure run-to-run variance,
establish generalization or turn development validation into a holdout.

The control is `calvin-trine-v4-lr1-seed17-20261230-c`; its command differs from
the preceding command only in run name and `--learning-rate-scale 1.0`. No
additional paid variants are planned in this milestone. Each call remains
bounded to 900 seconds, with no retries or concurrent GPU training calls.
