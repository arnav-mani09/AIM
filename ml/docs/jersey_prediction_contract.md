# Preserve the jersey model's double-zero label

Both OCR filters already preserve `"00"` as distinct from `"0"`; the classifier's
encoder likewise represents it as two zero digits. Prediction discarded every
two-digit state beginning with zero, including `"00"`. A mock model certain of
double zero therefore could not return the very label it was trained to encode.

Prediction now keeps the double-zero candidate separately, after the existing
100 candidates (`"0"` through `"99"`). Existing candidates retain their head
probabilities and labels. Unsupported `"01"` through `"09"` remain excluded,
matching the existing OCR filtering contract. Probabilities are not renormalized,
thresholds are unchanged, and no checkpoint layout or weights change.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
  ml/.venv/bin/python -m unittest ml.tools.test_jersey_prediction_contract -v
```

Four tests use synthetic logits and mocked tensors, with no model loading,
images, inference, training, network, or artifact writes. Before changes, the
double-zero and zero-distinction tests failed and the complete 101-candidate
request errored; all four now pass, including every existing numeric label.
This establishes representational consistency, not jersey-recognition accuracy.
