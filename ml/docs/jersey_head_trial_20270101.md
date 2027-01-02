# Bounded jersey-head adaptation — preregistered January 1

## Protocol fixed before running

Use the existing local `all.pth` reader, strict-loaded into the identical
architecture without downloading ImageNet weights. Freeze its ResNet18 body
and batch-normalization buffers. Train copies of only its three existing linear
number heads on cached, unaugmented CPU float32 features. Preserve original
weights and write any candidate separately. No deployment or threshold change.

Eligible data are eight confirmed nonzero number crops across five source-image
hashes from the two human review packets. Four single-zero readings remain
quarantined for roster conflict; unreadable/uncertain crops receive no digit
target. No roster identity or official scorer is a training input.

Run one all-eight feasibility fit and five leave-one-source-image-out fits,
always warm-starting from the **original** heads, not a preceding fold. Each fit
uses 40 full-batch AdamW steps, learning rate 0.001, weight decay 0.0001 and seed
zero, with the existing length/first/second digit losses. No hyperparameter
search, retry, unfreezing or second experiment is authorized by this protocol.

Source-image grouping prevents same-frame crops crossing a fold, but does not
guarantee independent players, scenes or games. All crops are exposed development
examples. Fold measurements are diagnostics, not held-out game accuracy.

Before adaptation, record the original model's predictions on both packets.
Evaluate the all-eight candidate on those same crops as **training fit** only.
Report each grouped held-out prediction separately. Keep the existing 0.85 crop
threshold. Unreadable/uncertain crops assess acceptance/abstention only; their
digit correctness is unknown. Single-zero reference-conflict crops remain
separate and cannot justify promotion or rewriting zero to double zero.

Also select 32 uniformly spaced crops from each current Mitty/Riordan training
extractor, without selecting by prediction or label correctness. Record baseline
versus candidate top-one changes and acceptance changes on these 64 crops.
Their labels are OCR-derived and historical checkpoint membership is unknown:
this is a forgetting/agreement control, **not accuracy or independent validation**.

The local run has a 180-second wall-clock cap, no automatic retry, no cloud job
and zero planned API/GPU spend. Hash-bound input/source receipts, finite tensors
and unchanged original checkpoint are required. Even perfect fitting of these
eight crops does not permit promotion; independent identity/event evaluation
and more representative labels remain missing.

## Completed result — candidate rejected

The fixed experiment completed locally in approximately five seconds of measured
trial execution, with 240 total head-optimization steps across six fits and no
paid compute. The original checkpoint and all hash-bound inputs remain unchanged.
The frozen backbone and all of its buffers are byte-for-byte tensor-equal in
the separate candidate. No production worker or model selection changed.

On the eight eligible crops, the original reader has two correct top-one
predictions, with two accepted at its existing 0.85 cutoff and just one of those
correct. The all-eight candidate fits all eight training labels, accepting seven
correctly. **This is training fit, not evidence of generalization.**

In leave-one-source-image-out diagnostics, only three of eight predictions are
correct. Five are accepted, but two of those five are wrong. Even this diagnostic
reuses one game and selected development contexts, not independent test games.
It does not establish improved recognition accuracy.

The all-eight candidate accepts two of eight unreadable/uncertain crops, compared
with none for the original. Their digits are not known, so call this unsupported
acceptance, not a measured false-positive rate. Among 64 fixed historical
agreement controls, 30 top-one outputs change and accepted outputs fall from 63
to 29. OCR-derived controls are not verified truth, but the drift is a strong
warning against replacing the current model with this tiny-data adaptation.

**Decision: do not promote the candidate or run a hyperparameter search against
these same labels.** More diverse verified number crops and independent
identity/event evaluation are needed. Fitting eight crops successfully verifies
the adaptation mechanics; it does not solve player attribution or box scores.

Private evidence is under the gitignored
`ml/data/experiments/calvin-trine-varied-approved-20270101/jersey-head-trial/`:
source/protocol snapshots, original predictions before training, input hashes,
per-fold predictions and head states, all-eight candidate, losses, control
predictions, timing and result receipt. Candidate SHA-256:
`f515ce4bf5895ad4ce0073e79c3ab794e181dacce53811fc5d4dde95257472df`.

The runner is the adjacent `run_jersey_head_trial.py`. It refuses to overwrite
its output directory, blocks network/DNS, uses no pretrained download, and
excludes quarantined, unreadable and uncertain crops from all optimization.
