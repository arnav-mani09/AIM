# Calvin–Trine first user-marked correction round

## Evidence and scope

The user supplied four marked screenshots on December 29, identifying separate
overlapping players and one clearly visible basketball. The screenshot circles
provide **partial human object-identity evidence**, not exact rectangle edges,
complete review of all 16 frames, jersey-number ground truth, or training approval.
The user explicitly could not distinguish the object in original Question 2.

Original screenshot bytes and SHA-256 bindings are preserved privately under
`ml/data/intake/calvin-trine-recording-20261229/player-review-08/`.
`human-observations-v1.json` maps each screenshot to its original frame hash,
recording timestamp and existing rectangle IDs. The parent decision hash and
separate receipt hash bind this partial review into the revised decision file.
All prior review revisions and source images remain unchanged.

## Applied draft changes

All coordinates below are source pixels, before any model preprocessing.
Geometry was drawn and checked by the assistant against native-resolution source
crops, **not** approved as exact bounds by the user.

| Frame | Existing/new rectangle | Action and final draft bounds |
| --- | --- | --- |
| 003 | `p9` | Separate white 5 from the overlapping guard; resize to `[1063,374,1174,549]`, including the visible extended arm. |
| 003 | `review-added-overlap-dark-guard-003` | Add separate dark guard at `[1060,374,1228,520]`, including the trailing visible shoe. Overlap between distinct person boxes is intentional. |
| 013 | `p6` | Separate the rear white player from the foreground teammate; resize to `[1804,749,2007,1147]`. |
| 013 | `review-added-foreground-white-player-013` | Add foreground teammate at `[1773,951,2055,1168]`; the body is cut off by the bottom image edge, with no invented off-image feet. |
| 015 | `p13` | User confirms a separate dark player left of white 3; resize visible head/arm extent to `[561,368,605,488]`, without inventing hidden lower-body geometry. |
| 014 | `review-added-occluded-white-player-014` | Add missed white player behind blue 5 at `[923,178,1049,347]`. This is assistant-only visual evidence, not user approval. |
| 013 | `p8` | Reject the gray-clad off-court person behind the padding as a live-player label. Source crop supports nonuniformed/off-court status; no specific role or referee relabel is claimed. |

The ball circled in the user's second screenshot corresponds to **frame 013
`p4`**, which was already labeled as a ball and remains unchanged. It is **not**
the ambiguous fragment in original Question 2, which is frame 006 `p6`.

The private revision chain is create-only: review-06 incorporates screenshot
evidence and initial source-pixel changes; review-07 refines the visible arm,
shoe and foreground bounds after native overlay checks; review-08 records the
baseline-person rejection and conservative frame-selection plan.

## Conservative training selection

The complete revised draft contains **155 boxes**: 112 player, 19 referee,
11 rim and 13 ball rectangles. One original candidate remains uncertain:
**frame 006 `p6`**, a narrow far-left image-edge fragment. Both the user and
source context leave its class unresolved. The clearly visible held ball in
that frame remains separately labeled `p3`; the fragment is not relabeled as
another ball on that basis.

`training-candidate-plan-v1.json` therefore excludes **the entire frame 006**,
not merely the unknown rectangle. Otherwise the fragment could become an
incorrect implicit background negative during detector training.

The remaining **15 candidate frames** contain 148 draft boxes: 106 player,
19 referee, 11 rim and 12 ball rectangles. This is a **selection plan only**,
not an exported or training-ready dataset. Every candidate's `approved_for_export`
is false, both human-completeness/all-classes flags remain false, and there are
zero exact human geometry approvals. Independent completeness/boundary review,
rim convention consistency and the existing export gates remain required.
The Calvin–Trine game remains exposed development material, not a holdout.

## Validation

- Reconstructed the actual review-08 ledger and editable tasks with the existing
  `recording_review` implementation; results exactly match the saved artifacts.
- Validated every original source frame hash and all screenshot/asset hashes in
  revisions 06, 07 and 08. Original prediction SHA remains
  `8aab8caf67fbcf38ec5e0824fbacaae87a3050e9b4ae1fc5ac1938ab77ad223f`.
- Compared every original review-05 rectangle against review-08: only the three
  stated resizes, one rejection and three additions changed. All other rectangle
  dictionaries, including the existing frame-013 ball, remain byte-value equal.
- Inspected native source/overlay crops for the four changed frames, the
  baseline nonplayer, and frame-006's ambiguous edge and preceding-frame context.
- **81 existing offline tests pass** across review, prelabels, downloadable
  packets and dataset export, with OS-level network denial. The dataset-specific
  reconstruction/inventory/delta assertions also pass.

Private reproducibility scripts and evidence crops are included in the immutable
revision inventories. No inference, new film decoding, paid training, dataset
export, checkpoint change, source-image rewrite or deployment occurred. Counts
describe annotation work, not measured detector or box-score accuracy.

## End-of-day handoff

The user asked whether this is a good place to stop. The correction milestone
is pushed in `0b171bc`; subsequent local work is preserved as follows.

- `annotation-airborne-02/`: two assistant-localized, ball-only partial drafts
  from existing cached frames at recording 406.0 and 406.5 seconds. Their
  nominal equivalent area-side sizes at square 960 input are approximately
  14.68 and 15.86 pixels. Other object classes remain deliberately incomplete;
  these partial labels must not be exported as full detector training labels.
- `annotation-airborne-03/`: canonical, untouched annotation tasks for those
  same two frame copies, retaining the original development game ID and source
  recording hash. No footage was decoded again.
- `detector-drafts-02/`: one completed, network-denied CPU run on exactly those
  two frames, using unchanged v4 checkpoint
  `d009e6911b10ba08a027d870f7fee01d1deddbd4d8290b01a7f0ab85ce795660`.
  The wall limit was 45 seconds; recorded elapsed time was 5.65 seconds.
  Torch reported four intra-op and one inter-op threads; OpenCV reported eight
  despite requesting one, so no overall four-thread guarantee is claimed.
- Both selected airborne balls were detected at the unchanged 0.20 cutoff,
  with scores 0.878 and 0.902. They are **positive controls, not demonstrated
  misses or evidence of a measured accuracy gain**. The 27 resulting candidate
  boxes across all classes still need visual review. No thresholds changed.
  Prediction SHA-256 is
  `30c3fa6bbf8448f09c3fb3912a362eede269f0a032778f155cab470ef13035da`.

No paid training, GPU job, checkpoint update or deployment was launched in this
session. The account screenshot resolved the billing-evidence question, but
the first experiment remains bounded to the previously authorized $5–$10.

Resume with native visual review of the two new detector drafts, complete
object/boundary review of the 15-frame candidate batch, and targeted occluded
or near-rim ball failure cases rather than assuming that all small balls fail.
Keep ambiguous frame 006 excluded; retain every prior revision and raw source.
Only after label-readiness gates pass should a bounded v4 warm-start training
run proceed. Compare on fixed development data and keep untouched-game testing
separate; do not claim box-score improvement from these detector controls.

## December 30 continuation

The next review rejected the empty-floor player candidate and preserved the
other 26 candidate identities as unapproved draft geometry. A bounded
three-frame check then exposed a net-transit ball candidate gap and two
missing rim candidates at unchanged cutoffs. Source-bound evidence, exact
limits and next gates are recorded in
`ml/docs/calvin_trine_near_rim_diagnostic_20261230.md`. No paid training or
production model change has occurred.

The subsequent rim/completeness pass supersedes the 15-frame selection above
with a conservative 12-frame plan, preserving this historical correction
record. Three proposed rim resizes and four missed-person additions remain
unapproved. The new plain-image review ZIP, four excluded-frame reasons,
verification results and exact remaining human action are documented in
`ml/docs/calvin_trine_label_readiness_20261230.md`.
