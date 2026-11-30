# Dataset export safety fixes — 2026-11-29

## Scope and evidence

This changes export behavior, not model metrics. Read alongside
`detector_data_audit.md` and `local_detector_baseline.md`: their historical
provenance limits, same-game split warning, incomplete-label uncertainty and
Menlo development-set status still apply. This is not another real-data audit.
Only temporary, generated 100×80 JPEG fixtures were exported during this work.
No Label Studio connection, inference, training, relabeling, dataset regeneration,
checkpoint modification, production threshold change or game reassignment ran.

Changed files: `ml/tools/export_dataset.py`, its new
`ml/tools/test_dataset_export.py`, and this document. `ml/train_modal.py` is
unchanged; its four-class contract is enforced by the exporter instead.

## Demonstrated defects and exact behavior changes

| Original behavior on synthetic inputs | New behavior |
| --- | --- |
| `mixed` sends one game's frames to both splits by time. | Reject `mixed` and unknown splits. Only whole-game `train`/`eval` are allowed. No automatic reassignment. |
| Different game IDs can alias one source and cross splits. | Reject cross-split shared `group_id` or resolved source `file`; reject duplicate game IDs before dictionary collapse. Optional `group_id` declares alternate cameras/encodes of the same real game. |
| Identical image bytes can appear in both splits. | Hash source bytes and reject exact cross-split duplicates. Duplicate task IDs, resolved frame paths and flattened image/label destinations also fail. |
| An empty completed result, or a result containing only an unsupported control type, produces an empty YOLO file and a COCO negative. | Empty completed submissions fail unless their task ID has explicit human-reviewed negative approval. Unsupported result types and absent result lists fail rather than becoming negatives. No annotation/cancelled-only tasks remain skipped; predictions are never substituted for labels. |
| The last completed annotation in API array order wins. | Require exactly one noncancelled annotation; multiple completed annotations need human resolution. No timestamp, ID or array-order guess chooses ground truth. |
| Class dictionary changes silently remap labels; multi-label rectangles silently use the first label. | Require exactly `0: ball, 1: player, 2: referee, 3: rim`; require one known label per box. Expansion requires a separate coordinated trainer/consumer change. |
| Only the first box supplies dimensions; labeled images are copied without decoding. | Fully decode each accepted image using existing Pillow; check every box's recorded dimensions against it. Corrupt images and nonnormalized EXIF orientation fail. |
| Negative, zero-area, out-of-frame, nonfinite or rotated coordinates are exported as ordinary axis-aligned boxes. | Reject them; do not clip, rotate, drop or otherwise repair labels silently. Require finite numeric percentage coordinates and positive in-image extents. |
| YOLO values use six decimals, potentially rounding tiny positive sizes to zero. | Emit 12 significant digits, preserving small positive normalized sizes. |
| Export deletes the existing dataset before later errors are known. | Refuse an existing output directory or symlink, including before login in the CLI. Validate all accepted inputs before creating output; ordinary write failures remove only the newly created directory. |
| Output order depends on class insertion and rectangle array order; historical inputs are not bound. | Sort classes, tasks and rectangles for deterministic training artifacts; save exact image bytes and hash-bound provenance. |

Local frame URLs are query-parsed, including percent encoding and other query
parameters. Require `frames/<game>/<filename>`; reject traversal, unknown games,
and symlinks escaping the frames root. Missing files fail before output creation.
Errors stop the entire export; invalid annotations do not quietly disappear from
the training distribution. Excluded tasks are intentionally not decoded.

## Snapshot/provenance contract

Each successful new export contains the existing COCO/YOLO layout plus:

- `source_tasks.json`: task-ID-sorted Label Studio response snapshot, including
  annotation/prediction metadata; semantic JSON serialization, not HTTP wire bytes.
- `provenance/classes.yaml`, `games.yaml`, `exclude_frames.yaml`: exact config
  bytes captured by the CLI before fetching tasks. Direct offline callers without
  config bytes get serialized effective configuration instead.
- `provenance/export_dataset.py`: exporter source bytes.
- `manifest.json`: schema version, accepted task/annotation IDs, annotation
  hashes, game/group IDs, source paths, assigned splits, image hashes, explicit
  reviewed-negative IDs, skipped/excluded counts, and SHA-256 of every other file.

The manifest does not hash itself. Retain its external hash with a future run.
Repeated identical snapshots produce byte-identical exports, including the
manifest. Reordered box arrays produce identical COCO/YOLO training files but
different source/annotation hashes, intentionally preserving evidence of the
actual supplied snapshot. Configuration and annotation hashes are not claims
of annotation correctness or historical checkpoint provenance.

Outputs contain minors' imagery and potentially annotator metadata: keep them
private under the existing ignored data tree. Do not commit them. The exporter
holds validated image bytes in memory until writing, avoiding a second source
read that could copy different bytes from those validated/hashed. This is bounded
by the export size, not a streaming implementation.

Directory creation is exclusive, not an atomic directory publication or external
tamper-proof archive. A process kill or power loss during writing can leave an
incomplete new directory; do not consume an in-progress export. Verify all
manifest hashes and annotation completeness before authorizing a training run.
The existing trainer does not enforce manifest verification or preserve a
run-bound checkpoint/prediction manifest automatically. These export fixes do
not certify legacy datasets or authorize uploading/training a fresh one.

## Validation and reproduction

Both existing environments pass all **35 tests**:

```sh
ml/.venv/bin/python -m unittest discover -s ml/tools -p test_dataset_export.py -v
ml/.venv-labelstudio/bin/python -m unittest discover -s ml/tools -p test_dataset_export.py -v
git diff --check -- ml/tools/export_dataset.py ml/tools/test_dataset_export.py ml/docs/dataset_export_fixes.md
```

The same suite was also run against `git show HEAD:ml/tools/export_dataset.py`
copied into a temporary directory. The test's `DATASET_EXPORT_MODULE` override
loads that file and adapts its original `main()` with a mocked login/session,
temporary YAML config, and temporary source/output paths. No real service is
contacted. Original result: **35 tests run, 32 assertion failures and 6 errors**
(including individual invalid-coordinate subtests); **31 test methods fail or
error, four pass**. Errors include the original unhandled missing-result key,
unknown-class key and URL parsing behavior, not merely a missing new function.
Assertions demonstrate actual acceptance of leakage/invalid boxes, destructive
replacement, ambiguous labels and nondeterministic box ordering. The four
passing controls preserve skip/cancel/exclude behavior and repeatability for
an unchanged input ordering.

Tests also bind every saved file hash, verify COCO/YOLO agreement and reviewed
negative metadata, reject a late invalid task without partial output, and
simulate write failure without touching an unrelated sentinel.

Future authorized exports must use a **new** output location via `--output`;
the default refuses the existing frozen `ml/data/dataset`. Only after actual
human review may `--reviewed-negative-task-id <id>` be supplied (repeatable).
Unused, excluded, skipped or box-bearing approvals fail to catch stale/typoed
approvals. Do not delete the frozen dataset to bypass this guard. The current
trainer still reads its fixed dataset path; promoting a separately reviewed
snapshot is a separate, explicit operation, not part of these fixes.

## Remaining human-label and new-game requirements

- A nonempty annotation can still omit visible balls, players, referees or rims.
  Code cannot infer completeness from missing class labels. Human frame-level
  completeness/adjudication remains necessary; explicit negative approval is an
  attestation, not an automated visual check. No synthetic negatives or labels
  were inferred for existing frames.
- `group_id`/source-path checks depend on truthful metadata. Alternate encodes,
  renamed copies, alternate cameras and near-duplicates need human game identity
  grouping; exact-byte hashing alone cannot establish independence.
- Menlo has already been used for checkpoint/cutoff selection and remains a
  development/validation set. Never move tuned-on games into a claimed untouched
  holdout. Generalization claims need genuinely new, human-labeled games with
  frozen protocol and no tuning exposure; no such evidence was created here.
- Empty splits/rare-class coverage, source consent, review quality, and future
  checkpoint/prediction provenance still need explicit readiness review. A valid
  export is structurally reproducible input, not proof of sufficient coverage,
  improved detector accuracy, or permission to train.
