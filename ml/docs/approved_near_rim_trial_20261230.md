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

Results will be appended after completion, including any failures and regressions.
