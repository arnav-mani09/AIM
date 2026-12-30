# Basketball fine-tuning readiness — 2026-12-29

## What changed

The existing bounded smoke launcher always used COCO starting weights. The
completed December 28 two-epoch run therefore tested the training pipeline;
it was not a continuation of the basketball v4 model.

`ml/tools/run_budget_training_smoke.py` now accepts an optional
`--init-checkpoint`. The default COCO path is unchanged. The optional path:

1. Inspects a four-class, 960-input AIM export locally with CPU-only
   `torch.load(..., weights_only=True)` before creating an experiment or
   entering the remote app. No detector inference runs.
2. Checks every key, tensor shape and dtype against a fresh YOLOX-M four-class
   architecture, and rejects nonfinite weights. Merely having four class
   heads is insufficient: YOLOX's partial-weight loading must not silently
   turn an incompatible export into an unintended partial initialization.
3. Copies validated bytes into the new experiment's private snapshot and
   checks SHA-256 again. Existing source weights and runs are not modified.
4. Uploads only to `initializations/<run>/<sha256>.pth`, using the existing
   non-overwriting, run-scoped volume upload. It does not replace shared COCO
   weights. The dataset continues to use its isolated `datasets/<run>` path.
5. On the remote side, copies initialization into the temporary training
   workspace, repeats architecture/finite-value/hash checks, and only then
   starts training. Invalid initialization cannot erase the existing output
   directory or start the training subprocess.
6. Records the initialization hash, dimensions, architecture check and mode in
   the new run summary. This starts a new optimizer/schedule; it is **not** a
   resume of historical optimizer state or epoch counters.

The bounded launch still pins L4, one container, two epochs, batch four,
900 seconds, two CPU cores, 8 GiB RAM and zero retries. This is not an
account-wide hard dollar cap. No new paid launch was performed here.

## Preparation-only command

Use the ML environment, which already has Torch, YOLOX and Modal. The backend
environment does not have Torch; default COCO-only preparation still works
without introducing a new Torch dependency there.

```sh
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
  ml/.venv/bin/python -B ml/tools/run_budget_training_smoke.py \
  --name basketball-warmstart-plan-20261229 \
  --init-checkpoint ml/runs/v4/aim_yolox_m.pth
```

Omitting `--launch` means no remote app/upload/spawn. The command would prepare
a new snapshot of the **existing** legacy dataset, not automatically include
Calvin–Trine drafts. It is an example, not a claim that this snapshot was
created or that a fine-tuning job ran. Preparation destinations are create-only;
choose a new name after an interrupted/failed preparation.

The explicit paid launch switch remains available, but **do not launch another
run until actual Modal spend is checked and the intended dataset has passed
label-completeness and split review**. No invoice total or new authorization is
inferred from a resource timeout. Repeating a smoke on old data is not a
substitute for adding trustworthy new examples.

## Actual local checkpoint preflight

The unchanged v4 export was inspected locally with OS network denial and four
Torch threads. All **606 tensors** match expected YOLOX-M shapes/dtypes and
are finite. The check took approximately 1.86 seconds, without model inference
or training. The 101,520,126-byte source retained its SHA-256:

`d009e6911b10ba08a027d870f7fee01d1deddbd4d8290b01a7f0ab85ce795660`

Private evidence:
`ml/data/experiments/warm-start-preflight-20261229/checkpoint-inspection.json`.
This establishes checkpoint compatibility, not basketball accuracy, semantic
class provenance, historical label approval or local/remote numerical parity.
No checkpoint was promoted or deployed. Remote integration remains mocked.

### Actual bounded synthetic CPU training step

A separate process, with network denied, four Torch threads and a 60-second
subprocess timeout, strictly loaded the same v4 state into YOLOX-M and ran
one forward/backward/SGD update in memory. Inputs were two random 64×64 images
with synthetic boxes for all four classes—not real footage, training images
or approved annotations. All **312 gradient tensors** were finite, updated
parameters remained finite, and a watched objectness bias actually changed.
The training operations took approximately 0.58 seconds after imports.

The original checkpoint hash remained unchanged. No trained checkpoint was
saved, no source footage was decoded and no paid compute ran. Evidence and
the exact create-only script are private beside the inspection report as
`synthetic-training-step.json` and `synthetic-training-step.py`.

This establishes a real CPU loss/backpropagation/optimizer smoke on existing
weights. It is **not** the 960-input, mixed-precision GPU pipeline, convergence,
useful new training, production promotion or an accuracy improvement. Its loss
value is deliberately not treated as a basketball quality metric. A dependency
deprecation warning was observed and left unchanged.

## Saved smoke-run training weaknesses

Read-only diagnostics use the completed December 28 run's cached predictions,
its own isolated validation snapshot and its saved training-input manifest.
The validation annotation hash and all 44 validation-image hashes match the
recorded input inventory. The report also records current prediction/summary
hashes. No new inference, threshold search or training ran.

At IoU 0.5 and the current worker's fixed class cutoffs, label-relative counts
are:

| Class | Cutoff | Matched labels | Missed labels | Unmatched predictions |
| --- | --- | --- | --- | --- |
| Ball | 0.20 | 18 | 9 | 3 |
| Player | 0.10 | 386 | 22 | 187 |
| Referee | 0.35 | 91 | 17 | 53 |
| Rim | 0.50 | 30 | 12 | 0 |

All nine missed labeled balls are in the 8-to-under-16-pixel equivalent area
side bucket at 960-input letterbox scale. Four 16-to-under-32-pixel labeled
balls match. This is a size diagnostic on **27 labeled balls**, not a new
deployment failure rate or evidence that all possible balls were annotated.
Incomplete legacy labels can also make real detections appear unmatched.

Private create-only output:
`ml/data/experiments/budget-smoke-20261228-b/fixed-cutoff-diagnostics-20261229.json`.
These 44 reused development frames do not establish full-game or held-out
box-score accuracy. The old v4 summary lacks a bound validation inventory, so
its headline AP is not used to claim a like-for-like gain over this run.
Applying worker cutoffs to cached validation output does not establish
worker preprocessing, GPU inference or tracking equivalence.

## Next training priorities and remaining gates

- Finish complete, independent review of the new recording's ball/rim/player/
  referee labels. All 154 original candidates have decisions, but five remain
  uncertain, missed-object search is incomplete and no human-completeness
  approval exists. The editable drafts are not ready for training export.
  A later source-bound review-05 adds two visibly missed rim drafts; the batch
  now has 153 editable boxes, but all approval/completeness flags remain false.
- Prioritize small airborne/partially occluded balls and visible missed rims;
  include true negative forearms, equipment, coaches and spectators. Do not
  use aggregate box-score agreement as a detector label.
- Freeze source-group splits before export. Calvin–Trine has already been
  inspected for development; it cannot become an untouched end-to-end test.
- Then run one bounded v4 warm-start experiment and evaluate fixed-cutoff
  detector metrics plus timestamped shot outcomes. Do not tune thresholds on
  the evaluation set or promote weights on aggregate detector AP alone.
- Player-number attribution, 2/3-point geometry, make/miss sequences and
  rebounds/turnovers require separate event-level evaluation. Detector training
  alone does not add a foul detector or solve jersey identity.

## Offline tests

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
  /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' \
  ml/.venv/bin/python -B -m unittest \
  ml.tools.test_training_warm_start ml.tools.test_training_contract \
  ml.tools.test_budget_training_smoke -q
```

Fifteen new toy-tensor tests cover strict CPU deserialization, metadata,
architecture/dtype/finite checks, RNG preservation, size bounds, remote path
scope, changed bytes, preserved prior runs, temporary-copy cleanup, bound run
summaries, preparation-only isolation and the unchanged L4 resource bounds.
The existing 65 contract/smoke tests remain passing. These are offline
contracts, not a successful remote warm-start run.
