# Approved varied-frame experiment — January 1, 2027

## Scope and label provenance

The user approved all eight full frames in the delivered
`AIM-8-Varied-Frames-Dec30.zip`, except two missing players circled in screenshots:
the foreground white-uniform player in frame 00 and the baseline navy number 10
in frame 04. The focus crops were also approved. This is not approval of unrelated
historical labels or a claim of model accuracy.

The delivered ZIP is bound by SHA-256
`2a97a6267295e572e38464b0dd2362a018924ad3b5f6eb62667e59e602aa1f38`.
The private preparation script verifies its CRC, unique members, original images,
regenerated viewing JPEGs, source-bound draft ledger and source hashes before
applying the corrections. The two screenshots are hashed in the approval receipt.
Circles identify objects, not precise rectangles: the assistant traced visible
source-image extents, without inventing hidden bodies. Source-pixel additions:

| Frame | Recording seconds | Class | Left, top, right, bottom |
|---|---:|---|---|
| 00 | 225.5 | player | 1330, 942, 1557, 1168 |
| 04 | 489.5 | player | 142, 211, 267, 458 |

Other approved boxes are unchanged, including the previously proposed focus
corrections. Native overlays were inspected after applying the two additions.

## Immutable training inputs

Private root: `ml/data/experiments/calvin-trine-varied-approved-20270101/`.

- `human-approval.json`: scoped approval, screenshot and packet hashes, boundary provenance.
- `human-reviewed-annotations.json`: completed annotations, not model predictions.
- `reviewed-eight-export/`: eight reviewed training images with 70 annotations:
  50 players, six balls, eight referees and six rims.
- `dataset/`: **790 training images / 8,788 annotations**; **44 validation images /
  585 annotations**. All inherited images/annotations remain unchanged, including
  the five previously approved referee removals. Validation is byte-identical.
- `verification.json`: manifest/trainer preflight, ID remapping and preservation checks.
- `prepare_approved_varied_20270101.py`: reproducible create-only preparation script;
  run with `PYTHONPATH=ml/tools:.` in the existing ML environment.

New image hashes were checked against both inherited splits before merging.
The game remains exposed training/development material, not an untouched test game.
Legacy label completeness is not retroactively established by these eight reviews.

## Precommitted bounded experiment

Run G: `calvin-trine-v4-varied-lr01-seed17-20270101-g`.
Initialize from original v4, not failed trial F; keep settings identical to E/F:
two epochs, batch four, learning-rate scale 0.1, seed 17, one L4, 900-second
timeout, two CPU cores, 8 GiB, zero retries and one container. Only the eight
approved training frames are added relative to F's input snapshot. Training size
and ordering necessarily change; this is not a guarantee of deterministic isolation.

The existing $5–$10 experimental allowance applies; the $29 account cap is not a
spending target. Check both December and January workspace billing at the month
boundary and verify no other active experimental job before launching. Workspace
snapshots are not finalized per-run accounting.

```sh
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
PYTHONPATH=ml/tools:. ml/.venv/bin/python -B -u \
  ml/tools/run_budget_training_smoke.py \
  --name calvin-trine-v4-varied-lr01-seed17-20270101-g \
  --dataset ml/data/experiments/calvin-trine-varied-approved-20270101/dataset \
  --init-checkpoint ml/runs/v4/aim_yolox_m.pth \
  --learning-rate-scale 0.1 --seed 17 --launch
```

## Evaluation and promotion gates

Use the same frozen 44-image development evaluation, original validation paths,
source hashes, 960-pixel CPU float32 input, YOLOX ValTransform, NMS 0.45,
IoU 0.5 and fixed class cutoffs as E/F. Compare against actual v4 initialization,
then E/F, checking matched annotation identities as well as aggregate counts.
Unmatched predictions are not independently proven false positives.

Measure the newly approved eight images separately as **training fit**, never
validation. Recheck earlier approved populations when useful. If candidate results
justify it, run the unchanged worker on the existing immutable eight-second
video-only diagnostic, keeping tracking and event rules fixed. Do not inject
official scoring labels into inference or lower gates to force the known basket.

No production weights, model thresholds or scoring rules change automatically.
No full-game scoring, jersey identity, two/three-point, rebound, turnover or foul
accuracy is established by a short detector experiment. Private images, user
screenshots, labels, checkpoints and account receipts remain gitignored.

## Execution status

Label preparation and manifest preflight completed. Training/evaluation results
will be recorded after execution; no accuracy gain or promotion is claimed yet.
