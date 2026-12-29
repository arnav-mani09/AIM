# Calvin–Hope geometry corrections — December 28, 2026

This follows the category-only v4 review. These are explicit **model-assisted
draft corrections**, not independent human adjudication or approved training
labels. No inference, training, threshold change or paid compute was run.

## Actual image work

Inspected the five unresolved regions at original pixel scale with broader
context and coordinate grids. Saved separate evidence crops; original JPEGs
and detector predictions remain unchanged.

| Frame / original ID | Action | Source-pixel bounds, left/top/right/bottom |
| --- | --- | --- |
| 010 p9 | Resize distinct left-edge orange runner | 0 / 552 / 244 / 790 |
| 013 p10 | Reject partial duplicate of orange defender p12 | — |
| 013 p12 | Include defender's extended hand and raised arm | 682 / 376 / 905 / 858 |
| 013 p8 | Include white shooter's previously omitted raised hand | 780 / 345 / 984 / 892 |
| 025 p10 | Separate white defender's extent from orange ball-handler | 410 / 448 / 589 / 691 |
| 026 p9 | Reject narrow duplicate of orange player already represented by p3 | — |
| 027 p6 | Retain distinct foreground white number 2; p8 is another player behind | unchanged |
| 025 review-added-orange-ballhandler-1 | Add missing individual orange ball-handler draft | 493 / 471 / 610 / 735 |

Overlap is not itself duplication. Some correct person extents inevitably
contain pixels belonging to another player. Occluded feet/limbs and motion blur
still need independent geometry adjudication; these pixel bounds are not
subpixel ground truth. Resolving the five listed candidate decisions does not
certify every object or box in these frames.

Also inspected all 21 retained ball candidates in separate 2× display crops
with their original rectangle overlays (`ball-geometry-1.png` through `3.png`).
No additional clearly justified ball-bound change was established in that pass;
the original ball coordinates were preserved rather than inventing more precise
edges on blurred/occluded balls. This was candidate-bound inspection, not a
full-frame missed-ball search or independent approval.

## Result and provenance

Private artifacts under `ml/data/intake/calvin-hope-recording-20261228/`:

- `combined-decisions-v5.json`: explicit decisions and a separate additions list.
- `combined-review-ledger-v5.json`: original rectangle evidence, source/frame
  bindings, correction reasons and proposed added rectangle.
- `editable-drafts-v5.json`: **320 draft boxes**: 226 player, 52 referee,
  21 ball and 21 rim. Original 336 minus 17 rejects plus one addition.
- `geometry-review-01/`: original-scale coordinate grids and corrected overlays.

Relative to v4, this removes two duplicates and adds one missing player. Across
the original candidates, decisions are 313 retain, 17 reject, four resize and
two relabel. The added player is separately identified; it is not presented as
an original detector output. No uncertain candidate decision remains in this
specific list, but all frames retain incomplete training-review status.

All resized, relabeled and added rectangles have no model confidence. Original
model scores remain in original evidence. Axis-aligned pixel bounds are
converted to percentage coordinates with zero rotation. Added IDs must use
the separate `review-added-` namespace and cannot collide with original boxes.

Additions require the original task package even when replaying a ledger. Its
manifest hash must match the original run and ledger; frame dimensions come
from that manifest, never from a proposed added box. This also works when the
detector produced zero boxes on a frame. An independent reviewer found an
empty-frame dimension bypass in the initial implementation; it was fixed and
covered by regressions before commit. A fresh re-review found no actionable
remaining issue.

## Reproduction and remaining training gate

Use new output paths; previous ledgers and drafts must not be overwritten:

```sh
ROOT=ml/data/intake/calvin-hope-recording-20261228
ml/.venv/bin/python ml/tools/recording_review.py \
  "$ROOT/annotation-batch-01" "$ROOT/v4-drafts-01" \
  "$ROOT/combined-decisions-v5.json" /new/path/ledger.json \
  --draft-output /new/path/editable-drafts.json
```

The source package and original run are required provenance, not training
approval. Full-frame missing-object inspection, all-class geometry correction,
and independent label approval still precede export. This entire game stays
training/development-only. Do not train on these drafts as though they were
human-approved annotations, or report candidate counts as accuracy.

## Validation

Thirty focused synthetic review tests pass. The complete offline pipeline
suite passes 967 tests. The actual v5 ledger and editable drafts reproduce
exactly with the final tool, and the original predictions retain SHA-256
`d718324b87f8e7de63d34f36334cd3be73f0137a857cda3dd3d7360a640f80b0`.
These checks establish correction-tool consistency, not label accuracy.
