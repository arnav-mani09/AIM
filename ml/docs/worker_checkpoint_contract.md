# Worker detector checkpoint contract

## Demonstrated gaps and bounded fix

`worker/vision.py:load_model` previously deserialized unrestricted Python objects
and trusted checkpoint class count/input size. Six synthetic test methods now
exercise that boundary without any detector forward pass or GPU access.

- A harmless custom metadata reducer was reconstructed by the old loader. The
  new loader uses `torch.load(..., map_location="cpu", weights_only=True)` and
  does not retry with unrestricted loading when custom objects are rejected.
- Three-class or five-class metadata was accepted before model construction,
  despite downstream AIM meanings being fixed to ball/player/referee/rim.
  Require an exact integer count of four; booleans and numeric strings are not
  accepted as counts. This does not prove class ordering or checkpoint lineage.
- Require a positive integer square input size and a nonempty string-keyed
  tensor state dictionary before constructing YOLOX or transferring to a device.
- Reject NaN and positive/negative infinity in parameter/buffer tensors. Three
  synthetic nonfinite cases passed the old boundary without rejection. Checking
  output boxes alone is insufficient if invalid model values yield no proposals.

The validation changes neither detector thresholds, preprocessing, class index
meanings, model architecture, nor valid CPU/CUDA precision selection. CPU stays
full precision; CUDA retains its existing half-precision conversion. Do not add
an unsafe-load fallback for unsupported historical full-object checkpoints.

## Verification on December 10, 2026

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
  ml/.venv/bin/python -m unittest worker.test_checkpoint_contract \
  worker.test_vision worker.test_timebase -q
```

The focused suite passes **37 tests**. The initial five-method suite, before
the fix, produced 19 failing checks and six errors; separate nonfinite-weight
tests reproduced three additional failures. Tests use synthetic tensor files
and fake model constructors; the custom reducer only appends an in-memory
marker. There are no real source films, network requests, or GPU allocations.
Combined ML/worker discovery also passes **594 tests** under network denial,
with the import-sensitive rescan safety suite kept separate as previously
documented.

The local `ml/runs/v4/aim_yolox_m.pth` also loaded through the final worker loader
on CPU in evaluation mode: four classes, input size 960, no forward pass. Its
SHA-256 before and after remained
`d009e6911b10ba08a027d870f7fee01d1deddbd4d8290b01a7f0ab85ce795660`.
This read-only compatibility check used the existing local Torch `2.14.1`
environment and four Torch threads. It does not verify the remote volume's
checkpoint bytes or the separately pinned worker runtime.

## Limits

No model inference, real-film decoding, training, checkpoint writes, deployment,
or accuracy evaluation occurred. Safe deserialization and finite tensors do not
certify model quality, authorized provenance, class semantics, or authenticity.
There is no new cryptographic signature, file-size/input-size resource cap,
concurrent-file-write lock, or complete architecture validation. PyTorch still
checks state-dictionary architecture compatibility during normal model loading.
Live worker/checkpoint rollout remains an independent release requirement.
