# Prototype jersey training arithmetic

The three-head jersey classifier masks the second digit of single-digit labels
with `-100`. Mean cross entropy over a batch containing only masked second-digit
targets is NaN, so the existing total training loss and reported epoch loss are
NaN on such batches. This does not establish that historical model weights were
corrupted: the ignored head's gradients can still be zero.

The second-digit term now sums valid losses and divides by the valid target
count, clamped to at least one. It remains exactly the existing mean over valid
second digits for mixed/two-digit batches, and is zero when none exist. Length
and first-digit terms are unchanged.

The loader also discarded every partial batch. A dataset smaller than the batch
size therefore had no batches, and larger datasets silently omitted the tail
each epoch. Partial batches are retained. Empty datasets and invalid epoch,
batch, or worker counts are rejected before model construction can request
pretrained weights.

## Verification

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
  ml/.venv/bin/python -m unittest ml.tools.test_jersey_training_integrity -v
```

Before changes, five test methods reproduced eight failing assertions/subtests.
The tests evaluate the actual loss expression extracted from `train_model` on
small CPU tensors and check loss values and gradients. Loader setup checks stop
before constructing a model. No model training, pretrained weight loading,
inference, images, network calls, or checkpoint writes run. These fixes establish
arithmetic/setup correctness, not improved jersey accuracy or label quality.

## Representable labels before model construction

The encoder also treated every non-single-digit string as a two-digit label,
silently truncating `123` to the encoding of `12`. It accepted labels such as
`01` and non-ASCII digits that the prediction vocabulary cannot represent.
Invalid rows or labels otherwise reached loader/model construction before
failing during training.

Encoding now requires the same 101-label vocabulary as prediction: ASCII
`0` through `99`, plus distinct `00`. Training validates every row's pair shape,
nonempty image-byte payload, and representable label before constructing either
the loader or model. This does not decode the payload or certify that those
bytes contain an image, the depicted number is correct, or the dataset is
independent of validation data. No training or model initialization runs in
these checks.

Four additional methods exercise the complete valid encoding set and early
rejection. Before changes, they reproduced 21 failing assertions/subtests and
four incidental errors. All nine training-integrity tests now pass; existing
loss arithmetic and valid-data loader controls remain unchanged.
