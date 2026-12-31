# Calvin–Trine v4 warm-start experiment: December 30

## Dataset preparation

The user approved the two final correction previews, completing the 12-frame
packet. A new private combined snapshot adds those 12 images and 112 boxes to
the existing detector training set:

- Training: **779 images, 8,684 boxes**, across Ontario, NoLimit and Calvin–Trine.
- Validation: **44 images, 585 boxes**, all from Menlo–Atherton. Its annotation
  bytes, image bytes and IDs are unchanged. This is reused development validation,
  not an untouched holdout or an end-to-end box-score test.
- The four excluded Calvin–Trine frames and separate unreviewed near-rim drafts
  remain excluded. No guessed background negatives are introduced.
- Legacy base labels retain their historical, unverified completeness status;
  new provenance does not retrospectively certify them.

The original legacy dataset is unchanged. A create-only normalized base records
the same two sub-`1e-9` negative-origin roundoff corrections as the earlier smoke.
Incoming image/annotation IDs are remapped without touching validation IDs.
Original approval tasks, confirmation receipt and both source manifests are
preserved in the combined snapshot's provenance. Source game names are checked
across splits, and the standard trainer preflight verifies references, geometry,
class meanings, exact-byte split leakage and the complete manifest inventory.

Private preparation and evidence:

- `ml/data/intake/calvin-trine-recording-20261229/prepare_combined_training_15.py`
- `ml/data/experiments/calvin-trine-merged-20261230/preflight.json`
- `ml/data/experiments/calvin-trine-merged-20261230/dataset/`

## Launcher integration

`ml/tools/run_budget_training_smoke.py` now accepts `--dataset`. Manifested
datasets are validated, copied byte-for-byte without roundoff normalization,
then validated again at both source and destination. A changed or tampered
source rejects. The original legacy normalization path and default CLI dataset
are unchanged. Existing output snapshots cannot be replaced, and copying a
verified snapshot into its own source tree is rejected.

Seven new synthetic checks cover manifest preservation, pre-copy tamper
rejection, missing manifests, existing/nested destinations, source changes, and
custom-dataset preparation without cloud initialization. **87 focused launcher,
training-contract and warm-start tests pass with network denied.**

## Bounded experiment plan

Use the unchanged v4 basketball checkpoint as initialization, not the prior
COCO smoke checkpoint. This starts a new optimizer/schedule; it is not an
optimizer-state resume. The checkpoint remains hash-bound to
`d009e6911b10ba08a027d870f7fee01d1deddbd4d8290b01a7f0ab85ce795660`.

The existing bounds remain: one L4 call, two epochs, batch four, 900 seconds,
two CPU cores, 8 GiB RAM, zero retries, and at most one container. The new run
uses unique dataset/checkpoint volume paths, not the shared default dataset.
No automatic production promotion or deployment is part of this experiment.

Read-only current billing summary and rates were retrieved before launch and
stored privately under `ml/data/experiments/calvin-trine-budget-check-20261230/`.
The summary reports approximately $0.55 metered and $0 billed for December at
that query, including storage adjustments and earlier compute. This is a point
in time, not a future charge guarantee. The listed function resource estimate
for the full 900-second bound is about $0.225; builds, storage, transfer and
unrelated jobs are separate. The user-approved first experiment budget remains
$5–$10; the account's $29 limit is not additional spend authorization.

Prepared launch command, requiring the explicit paid switch:

```sh
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
  ml/.venv/bin/python -B -u ml/tools/run_budget_training_smoke.py \
  --name calvin-trine-v4-2epoch-20261230-a \
  --dataset ml/data/experiments/calvin-trine-merged-20261230/dataset \
  --init-checkpoint ml/runs/v4/aim_yolox_m.pth --launch
```

The command above was subsequently executed once. Matching team points alone
cannot validate shot values, player attribution, rebounds, fouls or turnovers.

## Completed run and promotion decision

The bounded call completed both epochs, validation and verified artifact
download. Its checkpoint has 606 finite, architecture-compatible tensors and
SHA-256 `5fc52db0d4f9be6aabf51dab1d85899901c31b6dacbf8130e5cb792b050f137f`.
The summary binds the exact combined dataset and unchanged v4 initialization.
GPU training validation COCO AP at IoU .50:.95 is **0.7866178684249588**.
This is detector AP, not 78.7% box-score accuracy.

Fresh v4 and candidate CPU evaluations each processed all 44 validation images
with identical images, annotations, source code, dependencies, float32
preprocessing, NMS and fixed confidence cutoffs. Input/source hashes were
checked before and after each run. No historical prediction cache was reused.

| Class | Cutoff | v4 matched / labels | Candidate matched / labels | v4 unmatched | Candidate unmatched |
| --- | --- | --- | --- | --- | --- |
| Ball | .20 | 21 / 27 | 21 / 27 | 0 | 2 |
| Player | .10 | 382 / 408 | 382 / 408 | 32 | 40 |
| Referee | .35 | 100 / 108 | 104 / 108 | 7 | 37 |
| Rim | .50 | 42 / 42 | 42 / 42 | 0 | 0 |

Equal totals do not imply equal detections: the candidate gains one labeled
ball and loses another, and gains eight labeled players while losing eight.
The referee change gains four annotations without losing any, but adds many
unmatched predictions. Unmatched predictions alone are not proven errors if
legacy annotations are incomplete. Native visual inspection does, however,
confirm the three highest-confidence unmatched referee examples are actual
maroon-uniform players. The two unmatched ball examples are real spare balls
beside bench chairs, not nonexistent objects; detecting them does not establish
correct association with the live ball. These are task-relevant regressions.

**Do not promote this candidate.** Production weights and cutoffs are unchanged.
The reused development labels and small sample do not establish generalization.
No end-to-end game, jersey attribution or box-score improvement is claimed.

## Training fit and next data work

A separate identical-protocol comparison on the 12 approved training frames
finds ball matches 8→9 of 10, player matches 74→76 of 79, referee matches 9→15
of 15, and rim matches 6→5 of 8. These are training-fit diagnostics, potentially
memorization, not independent validation or evidence that more epochs will help.

The dataset coverage audit finds only five training ball labels with a short
side below eight pixels at input size 960. Of the ten newly reviewed ball
labels, none are below eight pixels and four are below sixteen pixels. The
201 training images without ball annotations are not newly certified negatives.
This identifies data-review priorities, not a proven explanation for every miss.

Two existing cached Calvin–Trine stills at recording times 190 and 390 seconds
were prepared as a separate targeted draft package, without new film decoding.
A bounded two-image v4 pass produced drafts; assistant review removed an
off-court coach false-player box and proposed a narrower rim box. The 390-second
orange fragment beside an official remains unresolved rather than being guessed
as a positive ball or approved as absent. The resulting **29 boxes on two frames
are unapproved drafts**, excluded from all training exports. Neither those frames
nor validation errors were silently added to training or used to alter cutoffs.

Private evidence is under the combined experiment directory: paired validation
results, `validation-comparison.json`, `validation-error-review/`,
`training-fit-diagnostic/` and `coverage-audit.json`. The next private draft
package is `annotation-ref-held-16/`, with predictions in `detector-ref-held-17/`
and partial corrections in `ref-held-review-18/` under the intake directory.

The post-run billing query reports approximately $0.72 metered and $0 billed;
the workspace metered total increased by $0.17 between queries. This is a
point-in-time workspace delta, not a finalized per-job invoice or a guarantee
against delayed charges. No second paid call was launched in this milestone.
**221 focused offline tests pass.** No deployment, threshold fitting, production
checkpoint replacement, installs or new human approvals occurred.
