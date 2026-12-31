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

## Completed results and decision

Both new calls completed two epochs, validation and artifact download. Each
downloaded checkpoint has 606 finite, architecture-compatible tensors. Both
summaries bind exactly the same consumed dataset hashes as the prepared snapshot.
The generated experiment logs confirm seed 17 and the requested base learning
rates. Production v4 and its thresholds are unchanged.

| Run | Base LR scale | Seed | GPU training COCO AP | Checkpoint SHA-256 |
| --- | --- | --- | --- | --- |
| Gentle follow-up `...-b` | .1 | 17 | .8107454449267463 | `9ff6a3a78bc52517b664c15fe39be64ab97dc4aa7b8e72fde23755acf4dc99fe` |
| Matched control `...-c` | 1 | 17 | .7940746576156246 | `9ea9096923021beb9dd89f12d4df30e3e0d98a8819baf212771bf6d2229186ff` |

Fresh CPU float32 evaluations processed all 44 development-validation images
for original v4 and each new checkpoint. All used identical source code,
annotation/image bytes, dependencies, runtime and fixed thresholds. Complete
provenance rechecks and recomputed-prediction comparison gates passed.

| Class (cutoff) | Labels | v4 matches / unmatched | Gentle matches / unmatched | Control matches / unmatched |
| --- | --- | --- | --- | --- |
| Ball (.20) | 27 | 21 / 0 | 22 / 1 | 25 / 1 |
| Player (.10) | 408 | 382 / 32 | 383 / 30 | 385 / 54 |
| Referee (.35) | 108 | 100 / 7 | 101 / 15 | 102 / 28 |
| Rim (.50) | 42 | 42 / 0 | 42 / 0 | 42 / 0 |

The gentle candidate gains one ball, one player and one referee annotation
without losing any previously matched annotations. The control gains four ball
annotations without losses, gains five players while losing two, and gains three
referees while losing one. All four newly matched control ball regions were
visually inspected: two player-controlled balls and two official-held balls.
Ball annotation recall rises from 21/27 (77.8%) to 25/27 (92.6%) in this small
development sample. **This is not 92.6% game or box-score accuracy.**

Unmatched does not mean nonexistent: the extra ball is a real spare ball beside
bench chairs, and some unmatched referees are real striped officials omitted
from the legacy annotations. However, native crop and contextual review also
confirms genuine referee-class mistakes: the gentle candidate labels a maroon
player as an official, and control examples include a nonuniformed sideline
adult and a baseline camera operator. Not all unmatched predictions were
adjudicated, so no actual-world precision estimate is claimed.

**Neither candidate is promoted.** The control is worth retaining for its ball
recall signal, but its extra player/referee predictions and training-fit rim
regression require work. Aggregate detector AP would rank these two candidates
differently from ball recall, illustrating why AP alone cannot be the release
criterion. One seed pair on reused development data cannot establish a reliable
causal advantage or generalization. No threshold fitting, validation relabeling,
full-video inference or end-to-end box-score test occurred.

Separate training-fit checks on the 12 approved new frames yield:

| Class | v4 matches / labels | Gentle | Control |
| --- | --- | --- | --- |
| Ball | 8 / 10 | 9 / 10 | 9 / 10 |
| Player | 74 / 79 | 74 / 79 | 75 / 79 |
| Referee | 9 / 15 | 12 / 15 | 15 / 15 |
| Rim | 6 / 8 | 6 / 8 | 5 / 8 |

These frames were used for training, so improvements can be memorization.
Evidence is create-only under the private combined-experiment directory:
`lr01-validation-comparison.json`, `seed17-control-validation-comparison.json`,
their error-review directories, two training-fit diagnostics, and
`seed17-checkpoint-validation.json`. Hashes were rechecked after all evaluations.

The latest read-only billing summary reports approximately **$0.83 metered and
$0 billed** for the workspace, versus $0.72 after the first trial and $0.55 before
it. These point-in-time workspace deltas are not finalized per-job invoices;
credits, adjustments and reporting lag remain possible. Both apps stopped after
completion. No additional paid jobs remain running or planned in this milestone.

## Higher-priority next step: contradictory legacy class labels

A read-only audit of all 779 training images / 8,684 annotations found seven
player/referee label pairs with IoU at least .75. Native source/crop review shows
**five clear cases where the same basketball player has both a player and a
referee label**. Proposed removal preserves the existing player annotation and
removes only these erroneous referee duplicates:

| Image ID | Preserve player annotation | Proposed remove referee annotation |
| --- | --- | --- |
| 732 | 7683 | 7691 |
| 717 | 7510 | 7509 |
| 717 | 7514 | 7515 |
| 579 | 5772 | 5780 |
| 51 | 480 | 481 |

This proves contradictory training supervision, **not that it caused the observed
model regressions**. Do not blanket-delete high-overlap pairs: image 776 really
has a striped official behind an overlapping player, and distant motion-blurred
image 756 remains uncertain. Both are retained without a deletion proposal.

The five removals are **assistant-reviewed proposals, not human approvals**.
No dataset or labels were changed and no corrected dataset was exported or
trained. A small create-only review packet contains a numbered PNG, exact
annotation proposals and instructions:

`ml/data/experiments/calvin-trine-merged-20261230/AIM-Five-Duplicate-Labels-Review.zip`

Approving these specific removals would not certify completeness of the remaining
legacy labels. The audit and source-bound proposals live in
`training-label-conflict-audit/` and `five-duplicate-label-review/`. The previous
12-frame human approval remains intact and does not extend to these new proposals.
Prioritize resolving this supervision issue before more paid hyperparameter
variants; broader tiny-ball coverage and independent end-to-end truth remain
necessary afterward.

### Subsequent user approval and correction

The user subsequently approved all five proposed referee removals. They are now
applied in the new private dataset
`ml/data/experiments/calvin-trine-corrected-20261230/dataset/`, with corresponding
COCO/YOLO changes and a source-bound approval receipt. The original dataset used
by the trials above remains unchanged. See
`approved_referee_label_corrections_20261230.md` for exact identities, verification
and the limited scope of approval. No corrected-label training has run yet.
