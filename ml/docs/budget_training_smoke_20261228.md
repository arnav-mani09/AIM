# First bounded training smoke — December 28, 2026

The user authorized a first experiment with a $5–$10 total budget. This run tests
the training path on existing labeled data, not complete-game box-score accuracy.
The proposed new online games are not present and have not been used.

## Preflight discovery

The original legacy dataset has 767 training images / 8,572 annotations and 44
validation images / 585 annotations. The existing strict preflight rejected two
player boxes whose x coordinates are approximately `-8.53e-15` and `-4.26e-15`.
These are tiny negative roundoff values, not material out-of-frame labels.

`ml/tools/run_budget_training_smoke.py` makes a new isolated snapshot. It zeros
only finite negative x/y origins within `1e-9`, records each exact change, binds
all snapshot files with SHA-256 hashes, and runs the unchanged dataset validator.
Material negative coordinates still reject. Original annotations/images are not
edited. Inventory verification does not retrospectively establish historical
source consent, independent validation, label completeness or checkpoint lineage.

## Launch bounds

- One run, two epochs, batch four, L4 only; no higher-cost GPU fallback.
- 900-second remote function timeout; CPU request/limit 2, RAM request/limit 8 GiB.
- Zero function retries and at most one container for the bounded function.
- Unique run and `datasets/<run>` volume path; no replacement of the shared
  default dataset and no change to production weights or deployment.
- Existing COCO starting weights; this is a smoke test, not a claim to improve
  the existing v4 basketball checkpoint.
- Preparation is the default; `--launch` is required for the paid action.

These resource bounds are not an account-wide hard dollar cap. Image builds,
storage, transfer and unrelated jobs are not bounded by a function GPU timeout.
Actual spend must be checked in Modal billing; no charge or accuracy result
should be inferred merely from starting an application.

## Verification before launch

65 focused training/snapshot tests pass offline, including non-overwrite,
roundoff logging, source preservation, malformed-data rejection and snapshot
path traversal rejection, pinned launch resources, interruption handling and
single-file source mounting. The complete ML/worker suite passes 919 tests with
network denied. No test launched a GPU job.

The only production helper change adds an optional validated dataset directory
to `train`; its default remains `dataset`, preserving existing CLI behavior.

## Actual attempt

```sh
PYTHONDONTWRITEBYTECODE=1 backend/.venv/bin/python -u \
  ml/tools/run_budget_training_smoke.py --name budget-smoke-20261228-a --launch
```

Attempt `a` was interrupted before a function call was recorded. Importing the
trainer as `ml.train_modal` made Modal package the whole local `ml` namespace,
including its data. The loader now imports the standalone `train_modal` module
from the ML directory; the second attempt confirmed that only the trainer Python
file was uploaded as function source. The intentional dataset upload remains a
separate explicit step. Original labels were not changed by packaging.

The corrected launch used `--name budget-smoke-20261228-b --launch`.

Private first snapshot and status:
`ml/data/experiments/budget-smoke-20261228-a/experiment.json`.
Local log: `/tmp/aim-budget-training-live.log`.
First application ID: `ap-OElXDqLHlQ9xS05VWcNYNz`.

Second snapshot/status:
`ml/data/experiments/budget-smoke-20261228-b/experiment.json`.
Local log: `/tmp/aim-budget-training-b-live.log`.
Second application ID: `ap-O3r2YqdDxUwgal4ftsTBon`.
Recorded bounded call ID: `fc-01MAZFS3P43CP9CD8V4V9Q52XT`.
Container diagnostics confirmed NVIDIA L4 and an actual YOLOX training process.

Published [Modal resource prices](https://modal.com/pricing), checked December 28,
give an estimated $0.225 for 900 seconds of L4 + two CPU cores + 8 GiB RAM at the
listed rates. This is a resource estimate, not an invoice or account-wide cap;
startup, build, storage and transfer remain separate. Actual charges are unverified.

## Verified outcome

Attempt `b` completed both epochs, validation and artifact download. The local
run record reports `completed`, and Modal reported application completion.

- Best detector COCO AP at IoU 0.50:0.95: **0.6115142033311506**.
- Validation: **44 reused development images**, with **960 prediction rows**
  spanning all 44 image IDs. This does not establish annotation completeness.
- Downloaded model: **101,520,126 bytes**, safely loaded locally using
  `torch.load(..., weights_only=True)`; four classes and input size 960 verified.
- Both original annotation SHA-256 values still match their pre-run values.
- Outputs: `ml/runs/budget-smoke-20261228-b/aim_yolox_m.pth`,
  `val_predictions.json`, `summary.json`, and `train_log.txt` (all gitignored).

The metric is detector AP, **not 61.15% box-score accuracy**. No complete game
was processed, no new footage or independent holdout was evaluated, and no
measured improvement over the current v4 model is established. This short run
starts from existing COCO weights; it is an engineering smoke test, not a
production candidate. No model was promoted or deployed. Actual billing remains
unverified; resource-price estimates are not invoice totals.

## Subsequent warm-start support

The completed run above remains a COCO-initialized engineering smoke; its
weights and results are unchanged. The launcher now optionally accepts
`--init-checkpoint` to start a new bounded experiment from a verified AIM
basketball export. See `basketball_warm_start_20261229.md` for the preflight,
cached class diagnostics, preparation-only command and remaining label/billing
gates. No additional paid run or accuracy gain is implied by that support.
