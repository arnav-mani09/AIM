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
