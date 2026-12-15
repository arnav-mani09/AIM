# Prototype jersey artifact alignment

The offline jersey reader/model used positional `zip` calls without checking
length or the identities available in OCR rows. Synthetic fixtures reproduce:

- Missing/extra OCR rows silently truncate training examples.
- OCR rows from another track/time or in reversed order are paired with the
  current crop bytes, potentially producing mislabeled training examples.
- Missing/extra model prediction rows silently truncate track votes.
- Incomplete OCR results overwrite an existing read file with partial output.
- A stale confident vote unsupported by the current OCR rows raises `IndexError`
  while constructing labels rather than explaining the mismatched evidence.

Before changes, six regression methods produced nine assertion failures and
one error. Training now validates count, row structure, finite nonnegative clock,
ordered track/time alignment, and supporting OCR for accepted votes. Integer
crop track IDs normalize to JSON string keys. OCR publication and model voting
require complete row counts. Failed OCR cardinality checks leave the existing
read file unchanged. No confidence threshold or voting rule changes.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest ml.tools.test_jersey_evidence_integrity -v
```

Nine tests cover failures, valid labels/votes, legacy numeric IDs, malformed
clocks, and successful publication. All input artifacts are temporary synthetic
data; no OCR, model loading, real-film decoding, training, or cloud calls run.

## Boundaries

This is not hash-bound provenance. Same-length predictions have no embedded crop
identity; stale/reordered predictions of equal length remain undetectable.
Matching OCR identifiers/times do not prove the crop bytes are unchanged, nor
that OCR or tracker identity is correct. Historical artifacts are not repaired.
Pickles remain trusted-local input, not an untrusted upload format. Safe training
still requires independent label completeness/quality review and held-out games.
