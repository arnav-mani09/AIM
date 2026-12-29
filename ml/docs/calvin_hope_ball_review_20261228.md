# Ball-candidate correction pass — December 28, 2026

## Actual annotation work

Inspected contextual crops for **all 32 frozen-v4 ball predictions** across
22 of the 28 prepared frames. Also inspected the original full frames at
recording 1440 and 1920 seconds. Recorded 21 retain decisions and 11 reject
decisions, each bound to the exact frame and rectangle ID with an explanation.
Retain means a visible basketball supports keeping the candidate for further
review, **not** that its box geometry or complete frame labeling is approved.

All decisions are **model-assisted, partial, not human-adjudicated**. No
annotations were submitted, dataset exported, or model trained. Predictions,
original tasks, checkpoint and source recording were not edited. The review
tool validates the saved frame bytes and draft/package identities; it does
not rehash the eleven-GB original recording or revalidate copyright permission.

## Concrete correction queue

| Frame | Recording second | Rejected rectangle IDs | Visual reason |
| --- | --- | --- | --- |
| `recording-009.jpg` | 152 | `p13` | Orange uniform/arm |
| `recording-020.jpg` | 475 | `p13` | Orange rim attachment |
| `recording-022.jpg` | 1440 | `p13`, `p16`, `p17`, `p18` | Jersey, shoulder, rim attachment, sleeve/hand |
| `recording-023.jpg` | 1560 | `p11` | Orange rim attachment |
| `recording-024.jpg` | 1800 | `p14` | Orange jersey/waist |
| `recording-025.jpg` | 1920 | `p13`, `p14`, `p15` | Rim attachment and orange shorts |

The same 1440-second frame has a real ball candidate `p14`, and the
1920-second frame has a real ball candidate `p11`; both were retained.
Therefore a blanket removal of orange detections would discard useful
positives. Corrected all-class labels must include both genuine balls and
the surrounding look-alikes as background.

**Do not report 21/32 as measured precision.** This is a development-selected,
model-assisted pass, not independently labeled evaluation. No visible-ball
recall denominator exists yet. The six zero-ball-prediction frames received
a subsequent full-frame visual inspection, recorded below; undetected
additional balls are not ruled out in the other frames.
Player/referee/rim completeness and box tightness remain
unreviewed. This package cannot establish box-score accuracy.

### Zero-prediction frame inspection

Inspected full frames `001`, `003`, `004`, `017`, `018`, and `027` at
recording seconds 12, 24, 26, 291, 293, and 2760 respectively. No sufficiently
clear ball was identified to justify adding a box in this pass. Frame 003
contains a crowded driving player's gather region; frames 004 and 018 have
possible holder/occlusion regions, while frame 027 is a dead-ball close view.
These observations do **not** prove absence, classify the frames as reviewed
empty negatives, or establish perfect recall. Keep their ball visibility
unresolved pending contextual/independent review. No boxes were invented.

## Source-bound review ledger

`ml/tools/recording_review.py` accepts an immutable prepared task package,
the completed draft run, and explicit decisions. It checks saved task/run/
prediction hashes, frame bytes, recording time, image identity, dimensions,
rectangle IDs, geometry and decision uniqueness before returning a ledger.
No model inference, service calls or training occur. Output is exclusively
created; existing output files cannot be replaced by the CLI.

The result has no Label Studio `annotations` and always declares:

```json
{
  "status": "partial_review_not_training_labels",
  "review_type": "model_assisted_partial",
  "human_completeness_review": false,
  "all_classes_reviewed": false
}
```

Private, gitignored evidence under
`ml/data/intake/calvin-hope-recording-20261228/`:

- `all-ball-review-1.jpg` through `all-ball-review-3.jpg`: contextual crops.
- `ball-decisions-v1.json`: explicit source-prediction-bound decisions.
- `ball-review-ledger-v1.json`: validated decisions with original rectangles,
  per-frame hashes, times and package/run provenance.

Reproduce into a new destination:

```sh
ROOT=ml/data/intake/calvin-hope-recording-20261228
ml/.venv/bin/python ml/tools/recording_review.py \
  "$ROOT/annotation-batch-01" "$ROOT/v4-drafts-01" \
  "$ROOT/ball-decisions-v1.json" /new/path/review-ledger.json

PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools ml/.venv/bin/python \
  -m unittest test_recording_review -v
```

## Remaining before training and evaluation

1. Independently resolve the six zero-prediction frames using nearby video
   where needed; leave offscreen/occluded cases unresolved rather than
   inventing boxes.
2. Correct box geometry and every on-court player/referee/rim on accepted
   frames; obtain independent completeness adjudication before export.
3. Review continuous event windows containing makes, misses and non-shots,
   with replay/gap exclusions. The eight made-basket candidate intervals are
   navigation aids, not a complete benchmark.
4. Use a new training snapshot, retain earlier games, and evaluate a candidate
   against frozen v4 on separate reviewed development footage. No part of this
   game belongs in the untouched final test set.

Thirteen synthetic review-tool tests cover evidence preservation, stale frames,
stale predictions, invalid/duplicate decisions, ambiguous IDs, substituted
recording context, dimensions, geometry, existing-output protection, annotated
draft rejection and refusal to claim human approval. The five recording
preparation/review modules together pass 31 focused tests.
