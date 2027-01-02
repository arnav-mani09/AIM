# Frozen jersey-reader comparison — protocol January 1

Compare the two existing readers on the exact twenty crops already reviewed:
the original `all.pth` ResNet18 reader versus existing EasyOCR preprocessing and
`best_reading` selection. This is a selected development diagnostic, not an
independent benchmark or a model-selection holdout. No new architecture, model
training, roster filter or official identity is introduced.

Use the existing eight nonzero eligible labels for number-correctness reporting.
Report the four single-zero reference conflicts separately without rewriting
them or using them to justify promotion. The eight unreadable/uncertain crops
assess acceptance only, not digit correctness.

Use the baseline predictions written **before any head adaptation** in the
previous fixed trial, checking the original checkpoint and reviewed-crop hashes.
Run actual `jersey_numbers.read_batch` on CPU, forcing the existing cached CRAFT
and English recognition weights and explicitly disabling downloads. Preserve
the existing CLAHE/resize/text options and 0.3 `best_reading` cutoff. Preserve
the neural reader's existing 0.85 cutoff. Different score scales must not be
presented as calibrated or directly comparable correctness probabilities.

Also record a diagnostic consensus: accept only if both existing readers accept
and their number strings match exactly, preserving `0` versus `00`. No threshold
search, fallback-to-roster or special case may be added after seeing results.
Consensus is not a deployed identity rule or proof of independent errors.

Cap execution at 180 seconds, with network/DNS forbidden, no package installs,
no weights download, no cloud spend and no automatic retry. Hash inputs,
cached weights, library source, options and output. This comparison cannot
validate full-game points or tracking and does not permit candidate promotion.

## Completed result — no reader replacement

The comparison completed on local CPU in approximately 21 seconds of measured
execution. Both existing EasyOCR weight files were present and hash-bound;
downloads were explicitly disabled, network/DNS blocked, and weights verified
unchanged afterward. No training, cloud job or production change occurred.

On the same eight eligible nonzero crops:

| Fixed method | Accepted | Accepted and correct | Accepted and wrong |
| --- | ---: | ---: | ---: |
| Original neural reader, cutoff 0.85 | 2 | 1 | 1 |
| Existing OCR reader, cutoff 0.3 | 7 | 6 | 1 |
| Both accept the same exact string | 1 | 1 | 0 |

These are counts on **selected, exposed development crops**, not representative
precision/recall or an untouched model-comparison benchmark. Existing thresholds
are different and their scores are not calibrated. The OCR reader still makes
a confident `5`-to-`6` error; six recovered numbers do not justify automatically
trusting its output or applying a roster guess to repair errors. Agreement
reduces accepted coverage to one crop and does not solve player identification.

All methods abstain on the eight unreadable/uncertain crops in this set. The
neural reader accepts two of the four quarantined single-zero crops; OCR and
consensus accept none. No true identity is inferred from those conflicts, and
none of them was included in the adaptation's training labels.

The result makes OCR a useful **next baseline to evaluate on more independently
reviewed crops and short track sequences**, not an automatically selected
replacement. Tracking identity switches, team attribution and event association
remain separate unsolved requirements for player box scores. More same-crop
head tuning or a stricter two-reader consensus is not an established solution.

Private, gitignored evidence is under
`ml/data/experiments/calvin-trine-varied-approved-20270101/frozen-reader-comparison/`:
input/weight/library-source hashes, protocol/source snapshots, raw OCR readings,
original neural predictions, exact agreement decisions and results. The adjacent
`compare_frozen_jersey_readers.py` runner refuses output overwrite. Its manifest
binds the preregistered document version; that preserved snapshot, not this later
results appendix, is the matching historical protocol.
