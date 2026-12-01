# Preprocessing parity audit — November 30, 2026 (Pacific)

## Scope and resume decision

**Synthetic-only completion; detector-output comparison remains unmeasured.**
The partial tool and test files already existed, untracked, on entry. They were
read before any transform execution, and exact original copies were preserved in
the new ignored directory `ml/data/labels/preprocess_parity_resume_20261130/`.
Their original SHA-256 hashes were:

```text
preprocess_parity_eval.py:      cdb7a172222c3221bd6e580ffb8577593dee8e17e623defbff0ce7b363fa75e3
test_preprocess_parity_eval.py: 44501f51f448686e4a314434ed17ff60cfe65cd2ccda8705b1d77e1f4ec8bc5b
```

Inspection found no `ml/data/labels/preprocess_parity_20261129` directory,
no parity/preprocess artifacts under `ml/data` or `ml/runs`, and no running
parity/baseline process. Existing cached Python bytecode is not evidence of model
execution or of an unused budget. No durable prior-attempt record was found;
**absence of artifacts does not prove that prior inference never started**.
Consequently no checkpoint was loaded, no still was decoded, and no detector
inference was attempted on resume. The optional eight-still experiment was neither
repeated nor expanded. There is no new detector timing, prediction, NMS comparison,
label-agreement score, or accuracy claim.

The historical baseline at `ml/data/labels/local_detector_baseline_20261112`
reports complete, post-run-verified execution. Its manifest hash independently
matches `4b8991eb63c17edba2a2647bdf62399b65873e843703ba116c0d7398723355c2`.
The existing checkpoint and source annotation bytes were rehashed and match their
baseline records (`d009e6911b10ba08a027d870f7fee01d1deddbd4d8290b01a7f0ab85ce795660`
and `9ec13b43e6e473d60b9387b0600df3be87b53c3d3fdf62da69aa916a4619a974`).
This is limited lineage verification, not a revalidation of all 119 historical
source records. The predetermined sorted IDs remain
802, 803, 804, 805, 806, 807, 809, 810; none was used for new inference.
See `ml/docs/local_detector_baseline.md` for baseline protocol and limitations.

## What was compared

The real installed `yolox.data.data_augment.ValTransform(legacy=False)` and the
unchanged `worker.vision.preprocess(..., "cpu")` were called, not reimplemented
stand-ins. Both take uint8 HWC BGR input, preserve BGR channel order, use nominal
`min(size / height, size / width)` and truncated resized dimensions, place content
at the top left, pad the bottom/right with exactly 114, and return contiguous
CHW float32 data on CPU without division by 255 or mean/std normalization.

However, reference preprocessing resizes **uint8** using OpenCV `INTER_LINEAR`
and only then converts to float32. The worker casts to float32 **before** Torch
bilinear interpolation with `align_corners=False`. Quantization and interpolation
arithmetic therefore differ; matching geometric conventions do not imply bitwise
parity. A constructed 4×4 pattern resized to 2×2 yields reference 0 versus worker
0.25 in all 12 channel elements. A constant-color resize also exposes tiny float
roundoff, so quantization alone does not explain every difference.

The nine fixed synthetic cases include odd landscape/portrait shapes, upscaling,
downscaling, square/identity geometry, a 960 target, distinct constant BGR channels,
and the quantization pattern. Tests additionally cover a spatial channel pattern,
unchanged inputs, right padding, same-shape batching, legacy-mode mismatch, and
extreme aspect ratios where truncation produces a zero resized dimension. That
last case fails in both libraries (different exception types); it is not supported
input. Grayscale/RGBA, arbitrary dtypes, heterogeneous batches and rectangular
targets are outside this three-channel uint8 square-target contract.

## Exact synthetic results

Private artifacts: `ml/data/labels/preprocess_parity_synthetic_20261130/`.
All nine input `.npy` files, source/dependency records, versions, transform source
text, and case order were frozen in a read-only manifest **before the first
comparison outcome**. Inputs were then loaded from those bound files. All 92
bound records and the manifest hash verified unchanged afterward. This is a local
hash binding, not an immutable archive or exhaustive binary/environment lock.

Manifest SHA-256:
`48a2c803d915b117f717ca4950c5ce04305f81649cf5d384cfe9b4c690d0c701`.
UTC creation `2026-12-01T05:56:30.447088+00:00` is November 30 in Pacific time.
Each case has its own result JSON; `result.json` reports complete **synthetic**
coverage and explicitly records `inference_attempted_on_resume: false`.

Absolute differences below are in unnormalized 0–255 input units across the
**whole padded tensor**, including identical padding. Decimals are rounded to
12 significant digits here; JSON stores the unrounded Python floats. Region-only
means, RMS, hashes and dimensions are also saved, so padding dilution is explicit.

| Input H×W → square size | Resized H×W | Changed / total elements | Mean absolute difference | Maximum absolute difference |
| --- | --- | ---: | ---: | ---: |
| Random 7×11 → 16 | 10×16 | 460 / 768 | 0.155439158281 | 0.742202758789 |
| Random 11×7 → 16 | 16×10 | 461 / 768 | 0.159924575438 | 0.703125 |
| Random 17×29 → 8 | 4×8 | 96 / 192 | 0.141031901042 | 0.6640625 |
| Random 29×17 → 8 | 8×4 | 93 / 192 | 0.138549804688 | 0.703125 |
| Random 13×13 → 8 | 8×8 | 190 / 192 | 0.295817057292 | 0.8671875 |
| Random 8×8 → 8 | 8×8 | 0 / 192 | 0 | 0 |
| Random 107×191 → 960 | 537×960 | 1546324 / 2764800 | 0.151964095818 | 0.800704956055 |
| Constant BGR 5×9 → 13 | 7×13 | 41 / 507 | 7.24190555851e-7 | 1.52587890625e-5 |
| Quantization pattern 4×4 → 2 | 2×2 | 12 / 12 | 0.25 | 0.25 |

Every padded region was exactly 114 in both arms; the identity case was bitwise
equal. Empty padding checks in square cases are vacuously true and separately
identified by zero padding-element counts. These samples establish numerical
non-parity, not a universal error bound or a recommendation to change production.

Environment: Python 3.10.13; NumPy 2.2.6; Torch 2.14.1;
Torchvision 0.29.1; YOLOX 0.3.0; OpenCV 5.0.0; supervision 0.26.1.
Torch reports four intra-op and one inter-op threads. **OpenCV reports eight
threads despite the existing helper requesting one with `cv2.setNumThreads(1)`**;
this audit does not establish an effective OpenCV thread cap. No inference ran,
so this must not be presented as a compliant four-thread inference trial.

## Commands and tests

Executed once for the synthetic artifact export, from the repository root:

```sh
OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4 NUMEXPR_NUM_THREADS=4 CUDA_VISIBLE_DEVICES='' ml/.venv/bin/python ml/tools/preprocess_parity_eval.py --synthetic
OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4 NUMEXPR_NUM_THREADS=4 CUDA_VISIBLE_DEVICES='' ml/.venv/bin/python -m unittest discover -s ml/tools -p test_preprocess_parity_eval.py -v
```

The tests ran before the export: **18 tests passed in 5.977 seconds**, no skips.
Logs reside in the resume directory. Tests also check fixed baseline selection,
same-size input mutation, output-directory refusal before dependency loading,
class-consistent matching, unchanged score cutoffs/coordinate restoration, and
CLI refusal of legacy inference entrypoints. Synthetic export refuses an existing
output directory rather than overwriting evidence. Its default output now exists;
do not delete it to repeat the experiment.

The original inference helper implementation remains for inspection, but the CLI
now requires `--synthetic` and rejects the old hidden `--child` path. It is not a
resume/retry authorization for those retained Python helpers. No network,
installation, GPU/MPS execution, paid calls, training, film decode, production
changes, commits, or subdelegation were used. Unrelated working-tree edits were
left alone. Numerical CPU preprocessing parity is **not accuracy, detector-output
parity, CUDA/FP16 equivalence, tracker/video equivalence, or live-weight identity**.
