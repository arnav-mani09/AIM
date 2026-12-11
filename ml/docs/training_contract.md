# Detector training input contract

## Demonstrated gaps

The original `ml/train_modal.py:main` checked only that the training annotation
file existed before removing the remote dataset and entering an upload. It did
not inspect validation annotations, image paths, category semantics or the new
exporter's manifest. Seventeen synthetic launch regressions against
`git show HEAD:ml/train_modal.py` all reach the mocked upload guard instead of
rejecting their invalid inputs. These are behavioral failures, not failures
caused by calling a newly added helper on the old module.

The installed YOLOX `data/datasets/coco.py` sorts category IDs and uses
`self.class_ids.index(obj["category_id"])` as the model class index. AIM's
experiment has four outputs, and `predict_val` writes that output index directly
as `category_id`. Therefore a dataset with reordered class meanings silently
changes what an AIM class means; one-based COCO categories also disagree with
the prediction writer. Matching the number of categories alone is insufficient.
Both splits must have exactly `0: ball, 1: player, 2: referee, 3: rim`.
Category array order itself is not significant and remains accepted.

The adjacent local detector baseline already captures inference-time input
hashes and checks decoded images. This change does not edit it or infer the
historical training data of its checkpoint. The shared export changes and their
tests/documentation were read but left untouched.

## Preflight behavior

`validate_training_dataset` uses only the Python standard library. `main` calls
it before any volume removal, listing, upload or spawn. The remote function
rechecks its local copy before deleting an existing run or starting YOLOX.
Each remote invocation copies into its own temporary directory and removes that
copy on exit. A reused container can no longer retain a previous invocation's
manifest or image files through the old shared `/tmp/dataset` destination.

- Require both COCO documents, nonempty image splits, the fixed class mapping,
  unique integer image/annotation IDs within each split, existing image/category
  references, positive integer image dimensions and finite positive in-frame
  rectangles. Empty annotation arrays remain legal for negative frames.
- Require unique single-component image filenames within a split. Refuse path
  traversal, absolute paths, files resolving outside the dataset root, missing
  files and non-files. Hash consumed image bytes; reject exact-byte overlap
  across train/validation. IDs may repeat across splits, as COCO permits.
- If `manifest.json` exists, require schema version 1 and a SHA-256 inventory
  covering both annotation files and every referenced image. Verify every listed
  file, including source/config/exporter provenance, not just the consumed inputs.
  Refuse malformed, incomplete or mismatched inventories and duplicate JSON keys.
  The manifest must not list itself; its external hash is recorded separately.
- Bound each JSON read to 64 MiB, each hashed file to 512 MiB, cumulative streamed
  file hashing to 128 GiB, each COCO image/annotation list to 100,000 records and
  the inventory to 100,000 entries. Metadata is separately bounded to three
  reads of at most 64 MiB. File hashing uses 1 MiB chunks and caches fingerprints.
  Exceeding a limit stops validation; there is no sampling or partial acceptance.

New successful runs include `training_inputs` in the existing `summary.json`:
class names, split counts, hashes of consumed annotation/image files, manifest
hash (if supplied), and `verified_inventory` or `legacy_unmanifested` status.
The existing fetch downloads that summary without changing its required files.
These records describe the inputs checked for this new run, not old checkpoints.

## Compatibility and limitations

### Run argument safety follow-up (December 10, 2026)

Run names previously entered `runs / name`, `shutil.rmtree`, local download
paths, and generated experiment Python without validation. A synthetic replay
against `bd21abb` with `name="../dataset"` reached the mocked deletion of an
existing directory outside `runs`; the sentinel was never actually deleted.
Unchecked zero/negative/noninteger epochs and batches could also reach dataset
replacement and remote launch before failing inside training.

Local launch, remote launch, and fetch now reject unsafe names before dataset,
filesystem, or volume side effects. Names must start with an ASCII letter or
digit and contain only ASCII letters, digits, dots, underscores, or hyphens,
with a maximum of 100 characters. This excludes traversal, absolute/nested
paths, quotes, control characters, and experiment-source injection. Existing
names such as `v1`, `legacy-run`, and `run.v2_2026-12-10` remain usable. Training
epochs and batch sizes must be positive integers (not booleans). Fetch-only
still ignores unused training sizes and does not require dataset validation.

Nine new test methods cover these boundaries, existing-target preservation,
valid experiment-source parsing, and fetch-only compatibility. All Modal,
training, filesystem escape, and network side effects are mocked or denied.
The training suite now passes **42 tests** on both existing Python environments;
combined training/export validation passes **77 tests** in `ml/.venv`:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools ml/.venv/bin/python \
  -m unittest ml.tools.test_training_contract ml.tools.test_dataset_export -q
```

The subsequent combined ML/worker discovery passes **588 tests**, retaining the
separate import-isolated rescan safety suite described in the scoring audit.

No training, image decoding, inference, volume operation, or deployment ran.
This guard does not add image decoding to the standard-library preflight,
serialize concurrent runs, change the intentional same-name rerun behavior,
or guarantee safe operation against concurrently modified/symlinked directories.

### Remaining limitations

- Manifest-less legacy datasets remain usable if their consumed inputs pass the
  structural checks. They are explicitly marked `legacy_unmanifested`; no source
  annotations, reviews, historical hashes or checkpoint lineage are invented.
  `--fetch-only` bypasses dataset validation and still works for historical runs.
- No checkpoint-loading, pretrained-weight selection, training hyperparameter,
  resolution, augmentation, inference cutoff or output-index behavior changed.
  The trainer still consumes its existing fixed dataset path. No frozen dataset
  was promoted, regenerated or changed.
- This is bounded input preflight, not a complete COCO schema validator, image
  decoder, annotation-completeness review or permission-to-train decision.
  Metadata dimensions are not compared with decoded images here. The exporter
  performs decoding for new exports; legacy inputs need separate readiness review.
- Hashes detect changes relative to the supplied inventory, not malicious
  replacement of both data and manifest. Removing the manifest selects the
  explicit legacy path. There is no trusted signature or external allowlist.
- Exact-byte separation is not whole-game independence. Game identity, alternate
  encodes, near-duplicates, source consent, review quality and untouched holdout
  status still require human review. A verified inventory is not proof of these.
- No filesystem lock or atomic snapshot is introduced. Inputs must be quiescent
  during validation/upload/training; concurrent volume replacement remains
  unsupported. Remote revalidation does not prove the uploaded copy equals an
  earlier local snapshot in a concurrent-write scenario.
- The summary does not bind checkpoint bytes, predictions, dependency/runtime
  versions or pretrained-weight bytes. No retrospective checkpoint provenance
  or model-quality/generalization claim is made.

## Exact offline validation

```sh
python3 -m unittest discover -s ml/tools -p test_training_contract.py -v
ml/.venv/bin/python -m unittest discover -s ml/tools -p test_training_contract.py -v
ml/.venv/bin/python -m unittest discover -s ml/tools -p test_dataset_export.py -v
git diff --check -- ml/train_modal.py ml/tools/test_training_contract.py ml/docs/training_contract.md
```

The training contract suite has **33 tests**. Modal is replaced in `sys.modules`
before the launcher is imported; uploads, spawns and fetches are mocks. Fixtures
live exclusively in temporary directories. Most tests intentionally use opaque
synthetic image bytes to isolate structural/hash behavior without a decoder.
Positive controls cover legacy and manifested launches with unchanged arguments,
negative frames, category array order, remote preflight ordering and legacy fetch.
An additional regression calls the remote preparation twice with generated
fixtures, rejects before training and verifies distinct, cleaned scratch copies.
Its legacy destination is redirected into the test's temporary directory.
A mocked successful remote run verifies the recorded input hashes, validation
copy availability during prediction, volume commit and subsequent scratch cleanup.

To reproduce the original launch failures without contacting Modal:

```sh
legacy_dir=$(mktemp -d)
git show HEAD:ml/train_modal.py > "$legacy_dir/train_modal.py"
TRAINING_CONTRACT_MODULE="$legacy_dir/train_modal.py" PYTHONPATH=ml/tools \
  python3 -m unittest test_training_contract.LaunchRejectionTests
```

Result: **17 tests, 17 assertion failures**, all at the deliberate
`attempted upload before rejection` guard. This command leaves only a temporary
source copy, not model or data artifacts. The original launcher's failure to
reject inputs is established without actually uploading or running YOLOX.

Also verified integration with the uncommitted exporter: its existing
`DatasetExportTests` temporary red/blue 100×80 JPEG fixture was exported, then
passed to `validate_training_dataset`; result was `verified_inventory` with
one image and one annotation in each split. The existing **35 exporter tests**
pass. No training, network, installation, real upload, real-data modification,
checkpoint write, deployment, commit or subdelegation ran.
