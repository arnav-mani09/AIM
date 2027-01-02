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
