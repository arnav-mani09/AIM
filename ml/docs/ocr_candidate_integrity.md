# OCR candidate integrity before votes and training labels

Both OCR-reading consumers accepted impossible probabilities above one and
non-ASCII/non-number labels; malformed shapes produced incidental exceptions
or were silently ignored. A bound pair of reads at confidence `2.0` could
produce a numbered-track vote and pass into automatically selected training
crops. Matching track/time tags alone did not validate its OCR payload.

Both consumers now require candidate pairs containing one or two ASCII digits
and a finite, non-boolean confidence in `[0, 1]`. Malformed collections and rows
raise explicit `ValueError`s before voting or training-data selection. Existing
cutoffs, exact-tie abstention, repeated same-number OCR boxes and the leading-zero
policy remain unchanged: `0`/`00` remain distinct, while `01` stays ignored.
No distribution-sum check is applied because OCR boxes are separate observations,
not mutually exclusive whole-number model hypotheses.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest ml.tools.test_ocr_candidate_integrity -v
```

Six synthetic methods reproduced 26 failing assertions/subtests and 12 incidental
errors before the fix. All pass afterward, including the actual vote and
crop/read-bound training-selection paths. These run no OCR engine, model loading,
training, inference, real-image decoding or network calls. The validation does
not prove the number is correct, calibrate confidence, certify source identity,
repair historical labels or establish improved jersey accuracy.

## Saved vote confidence before training selection

The saved track-vote artifact had a separate trust gap: NaN/Infinity or boolean
confidence bypassed the training-label cutoff, while malformed row structures
raised incidental exceptions. Training selection now requires a track-keyed
mapping of vote objects, finite non-boolean confidence in `[0, 1]`, and either
an unresolved number or a supported model label. Missing confidence keeps its
legacy zero default; valid below-cutoff/unresolved votes remain excluded.

Two additional methods reproduced five failed assertions/subtests and six
incidental errors before this validation. They pass after it. Valid confidence
values are still only declared scores, not evidence of calibration or semantic
label correctness; no training dataset or historical vote file was rewritten.
