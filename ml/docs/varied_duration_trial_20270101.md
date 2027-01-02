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

## Completed result — not promoted

H finished successfully; its app was stopped with zero remaining tasks.
The checkpoint is 101,520,126 bytes, with 606 finite architecture-compatible
tensors. SHA-256:
`82b0a96adfd468f6bfc23ccabed22fcf1911ade4962f5f4f49361f1ecf57c8b0`.
Best trainer COCO AP is 0.8048610710796723, compared with G's
0.8056171818422405; neither is end-to-end box-score accuracy.

The fixed 44-image development comparison uses IoU 0.5, NMS 0.45, 960-pixel
input, CPU float32, and ball/player/referee/rim cutoffs 0.20/0.10/0.35/0.50.
Dataset, initialization and non-duration settings were checked for equality.

| Class | Labels | G matched / unmatched | H matched / unmatched |
|---|---:|---:|---:|
| Ball | 27 | 22 / 1 | 24 / 3 |
| Player | 408 | 384 / 33 | 388 / 62 |
| Referee | 108 | 101 / 16 | 101 / 21 |
| Rim | 42 | 42 / 0 | 42 / 0 |

Unmatched means no annotation match under this protocol, **not adjudicated false
positive**. The validation set has been repeatedly exposed to development; it is
not an untouched holdout. More matches with substantially more extra boxes is
not a clean accuracy win.

Visual review confirms newly matched real balls at annotations 129 (waist) and
461 (held). Player gains at 143, 389, 403, 447 and 583, with loss at 373, are
mostly geometry, partial-box or duplicate effects on people already detected,
not five newly discovered players. Extra lower-confidence boxes remain, and the
entire unmatched population has not been adjudicated.

On the eight approved **training** images H matches all six balls, all fifty
players, all eight referees and five of six rims; unmatched counts are two
balls, three players, zero referees and two rims. This measures exposed training
fit only. The known rim failure remains despite the longer schedule.

Actual 10-FPS worker replay on the same immutable eight-second diagnostic
completed 80 observations in 75.92 seconds: raw attempt at 3.5, `made=false`,
evidence zero, dead-ball rejection, and **zero published events**. No full-game
or player-attribution improvement was established.

January workspace metered snapshots moved from $0.03648732 before G to
$0.27648732 after H, a $0.24 difference across both experiments; billed cost
was zero in those snapshots. This is not finalized isolated per-run accounting.
The account cap is not a training target. Both experimental apps are stopped;
no further paid sweep is planned from this result.

## Verification and next priority

`followup-verification.json` privately records the H checkpoint inspection,
recomputed comparisons against v4, unchanged dataset contracts, recomputed
training-fit metrics, and source-bound replay manifests. Existing offline
review/export/training/evaluation tests pass (196), as do make-rule tests (32).
Artifacts, recordings, labels, weights and account receipts remain gitignored.

**Keep production unchanged.** The useful next work is independently validating
the sampling/live-view bottleneck and establishing reliable jersey reading and
track attribution, rather than optimizing detector fit alone. The native-source
G 20-FPS diagnostic recovers a raw make, but default publication still drops it;
its experimental view-window result is described separately in
`ml/docs/approved_varied_trial_20270101.md`. Neither experiment establishes
two-versus-three classification, player totals, rebounds, turnovers or fouls at
full-game demo quality. Human review of the eight-crop jersey-readability packet
is now recorded in `ml/docs/approved_varied_trial_20270101.md`: four readable
numbers and four unreadable crops, with tentative guesses explicitly excluded.
This supplies a small diagnostic and training-candidate set, not sufficient
evidence to launch another paid run or promote the number reader.
