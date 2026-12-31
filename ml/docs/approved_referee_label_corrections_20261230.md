# Approved duplicate-referee corrections: December 30

The user explicitly approved removing the referee box in all five numbered
examples from the duplicate-label review sheet. That approval covers only those
five removals, not a broader completeness review of the legacy training set.

The corrections were applied to a new private snapshot:

`ml/data/experiments/calvin-trine-corrected-20261230/dataset/`

The original combined dataset and its historical training/evaluation artifacts
remain unchanged. Future experiments testing these corrections must explicitly
use the corrected dataset path rather than the earlier merged snapshot.

## Exact changes

- Remove referee annotations **481, 5780, 7509, 7515 and 7691**.
- Preserve their five corresponding player annotations, including all geometry.
- Apply matching removals to the four affected YOLO training-label files; two
  approved duplicate boxes occur in the same image.
- Retain the uncertain blurred case (referee annotation 8008) and the legitimate
  official behind an overlapping player (referee annotation 8269).

The corrected training split contains **779 images and 8,679 annotations**:
582 balls, 5,869 players, 912 referees and 1,316 rims. Validation remains 44
images and 585 annotations with byte-identical annotations, labels and images.

## Verification and provenance

The correction script checks the source manifest, exact reviewed annotation
dictionaries, corresponding player dictionaries, source image hashes and source
COCO-to-YOLO agreement before copying. It rejects an existing output rather than
overwriting a prior snapshot. Afterward it verifies that precisely the five
approved annotation IDs disappeared and every remaining annotation is identical.

A complete file inventory confirms that the only changed inherited files are
the training COCO annotations, four YOLO training labels and the manifest. All
image bytes, validation files and other inherited files remain unchanged. The
trainer's manifest-aware preflight passes on the corrected dataset; the original
source inventory and preflight are checked again after preparation.

The private approval receipt records the user's exact instruction and approved
IDs. Copies of the original proposals and parent manifest preserve the prior
draft state; their historical pending flags do not replace the subsequent scoped
approval receipt. No retrospective completeness approval is inferred.

Private evidence:

- `calvin-trine-corrected-20261230/human-approval.json`
- `calvin-trine-corrected-20261230/verification.json`
- `calvin-trine-corrected-20261230/dataset/provenance/five-referee-removals/`
- `calvin-trine-corrected-20261230/apply_five_referee_removals_20261230.py`

Paths above are relative to `ml/data/experiments/`. Footage, labels and private
review assets remain gitignored. This milestone performs no training, inference,
threshold adjustment, production-weight replacement or deployment. Correcting
contradictory labels does not itself establish a measured accuracy improvement.
