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

At this preparation checkpoint, the new paid call has not been launched.
Successful preparation is not measured accuracy improvement. The resulting
candidate must be evaluated before any promotion; matching team points alone
cannot validate shot values, player attribution, rebounds, fouls or turnovers.
