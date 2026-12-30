# Calvin–Trine bounded player/referee/rim review — 2026-12-29

**MODEL-ASSISTED PARTIAL. Not human-approved, not complete, not training labels.**

## Scope and actual visual inspection

Reviewed original full-resolution JPEGs using `view_image`, then inspected
new source-resolution overlays showing every original predicted rectangle:

- `recording-007.jpg`, recording 240 seconds: nine player, three referee and
  one rim candidate; all 13 non-ball candidates received explicit decisions.
- `recording-012.jpg`, recording 326 seconds: one player and one rim candidate;
  both non-ball candidates received explicit decisions.
- `recording-015.jpg`, recording 3954 seconds: ten player, two referee and one
  rim candidate; all 13 non-ball candidates received explicit decisions.

All three originals are 2088 × 1168 pixels. Also inspected the existing
`detector-review-01/overlay-007.jpg` and `overlay-012.jpg` (ball/rim emphasis),
and two newly generated, unscaled original-image crops: frame 007 at
`[1710,450,1940,770]` and frame 015 at `[520,330,750,750]`.
The original frame 007 contains a loading-spinner graphic; no obscured body
geometry was inferred behind it. Frame 012 is a close basket view, not a
wide-court completeness example.

Read annotation manifest/tasks, frozen draft predictions/run metadata, the
existing `recording_review` implementation, intake documentation and ball
decisions v2. No new inference, film decoding, network requests, installs,
cloud runs, training, checkpoint changes or commits were performed.

## Decisions

Twenty-eight new non-ball decisions: **25 retain, one reject, one resize,
one uncertain**. These cover 20 player, five referee and three rim draft boxes.
Retain means the visible object supports retaining the approximate existing
draft; it does not mean pixel-perfect human-approved boundaries.

Concrete changes and unresolved evidence:

1. **Reject frame 012 `p1` (player).** Its source-pixel bounds are
   approximately `[407.00,524.50,666.29,1161.43]`. The region follows the white
   basket support and maroon padding, not a player. Background spectators do
   not justify a single equipment-sized player rectangle. This is a visible
   false positive even though the original score was 0.892.
2. **Resize frame 007 `p11` (referee)** from approximately
   `[1822.96,494.01,1911.64,744.89]` to **`[1790,494,1912,745]`**. The native crop
   shows the official's visible leftward extended hand outside the original
   left edge. Only the visible hand motivates the expansion; no occluded
   anatomy was reconstructed.
3. **Uncertain frame 015 `p13` (player).** A real dark-uniform player's head
   and partial upper torso appear behind white number 3. The tiny original
   draft, approximately `[563.32,384.62,603.41,480.56]`, covers that fragment.
   It is not rejected just because its score is 0.222. Full-body geometry and
   the intended occlusion convention require further review. No speculative
   full-body resize was supplied.

No relabels or new non-ball additions were warranted in this bounded pass.
Rim drafts are retained as approximate hoop-localizing boxes; the review does
not settle a rim-only versus rim-plus-net boundary convention. Hidden body
extents, off-image feet and background bench people were not fabricated into
new labels.

## Create-only private artifacts

All private outputs are beneath
`ml/data/intake/calvin-trine-recording-20261229/player-review-02/`:

- `decisions-player-v1.json`: 28 new explicit decisions only.
- `ledger-player-v1.json`: generated with `recording_review.build_review`;
  binds each decision to original rectangle, frame hash, recording second,
  package/tasks/predictions/run hashes and decision-file hash.
- `source-pixel-geometry-v1.json`: full floating-point source-pixel bounds
  derived from original normalized geometry, plus the exact replacement
  rectangle for the one resize. Documentation values are rounded only for
  readability; this sidecar and source-bound ledger preserve the geometry.
- `decisions-combined-ball-v2-player-v1.json` and
  `ledger-combined-ball-v2-player-v1.json`: inherited ball-v2 decisions and
  addition combined with this pass, with the original ball decision file's
  SHA-256 explicitly recorded. Inheritance is not a claim that every ball
  decision was newly visually adjudicated here.
- `editable-drafts-combined-v1.json`: generated via
  `recording_review.corrected_drafts`, preserving earlier ball-v2 rejection
  and missed-ball addition while applying this player/referee pass. Contains
  predictions, not annotations; uncertain `p13` remains flagged, not removed.
- `all-boxes-007.png`, `all-boxes-012.png`, `all-boxes-015.png`,
  `referee-007-native-crop.png`, `overlap-015-native-crop.png`: inspected local
  evidence derivatives; original image bytes remain unchanged.
- `render_evidence.py`, `build_outputs.py`: local reproducibility scripts;
  final artifact writes use exclusive-create mode. Do not rerun over existing
  output names. No existing review artifact was overwritten.

Original prediction SHA-256:
`8aab8caf67fbcf38ec5e0824fbacaae87a3050e9b4ae1fc5ac1938ab77ad223f`.
Inherited ball-v2 decision SHA-256:
`78a07f3ba9b2f0ae59b22ebf08a0d57ea9cc6d86f302f776aded50e05c5d31b5`.

## Verification and remaining coverage

Both ledger builds passed the existing `recording_review` validation,
including original frame-byte hashes for all 16 packaged frames and binding
to original tasks/predictions. Focused read-only assertions verified that the
equipment false positive is absent, the earlier false ball `005/p6` remains
absent, the frame-011 missed-ball addition survives, frame `015/p13` remains
uncertain, and every edited task keeps human-completeness/all-classes flags
false with no annotations. The combined output has 153 draft boxes versus
154 original: two rejections plus the inherited addition. These counts are
artifact bookkeeping, not accuracy or evidence of completeness.

Only three of 16 package originals were visually inspected in this pass.
The other 13 frames were hash-validated, **not visually reviewed here**.
Of 141 original non-ball predictions, 28 received decisions in this pass;
113 remain unreviewed by this pass. One of the 28 is explicitly unresolved.
This is candidate coverage, not a recall denominator. Missed-object search,
all-classes completeness, replay/camera-state adjudication, boundary-policy
agreement and independent human approval remain outstanding even on these
three frames. Existing ball-v2 work remains separate inherited evidence.
No detector performance percentage or model-accuracy gain is claimed.

## Later solo completion checkpoint

The v1 report above describes this bounded pass, not the final inventory.
Subsequent review-03 and review-04 ledgers now assign a decision to every
original candidate across all 16 frames: 140 retain, seven reject, two resize
and five uncertain. Four added objects produce 151 editable boxes after
rejections. The complete action count is 158, including additions; it is not
a ground-truth object denominator. Details and open missed-object cases are
in `calvin_trine_accuracy_intake_20261229.md`.

All revisions remain create-only private artifacts. The new combined ledger
and drafts retain false human-completeness/all-classes flags and contain no
annotations. Candidate review does not satisfy independent human approval,
exhaustive object search, agreed occlusion/rim geometry, or exporter gates.
