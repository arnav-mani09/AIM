# Calvin–Trine accuracy development — December 29, 2026

## Source and scope

The user supplied a new recording plus ten box-score/play-by-play screenshots.
Screenshots identify Calvin–Trine, February 22, 2025. User reports 720p broadcast
quality, ad-only cuts, and buffering freezes without gameplay skips. These are
user reports, not an independently verified completeness guarantee.

Source is read-only at the supplied Desktop location. SHA-256:
`677ec28570a54b0167fc9ac9b97a5604e5f72ee1a8ad9f01f4a1abc0ed404f1b`.
ffprobe: 21,421,130,592 bytes, 6112.283333 seconds, H.264, 2088×1168 screen
capture, nominal 60 FPS; one video stream and no audio. Capture dimensions do
not establish 1080p source detail. No source transcode or modification occurred.

Private evidence stays gitignored under
`ml/data/intake/calvin-trine-recording-20261229/`. Original screenshots are
copied with hashes into `supplied-evidence/`. `recording/intake.json` binds
the full source hash and 18 sparse full-game samples. The intake speed argument
of 1 is provisional, not a user-confirmed speed. No global speed is verified.
This is exposed development material, never an untouched holdout.

## Official reference, independent of model output

`sidearm_reference.py` parses official HTML into 507 source-identified desktop
events and 68 scoring makes. All 19 players' FG/3PT/FT makes and points reconcile
to the supplied game and half totals. See `sidearm_reference.md` for the parser
contract and its separate real-reference checks. Duplicate mobile descriptions
are excluded; same-clock free throws remain separate. Jersey `00` stays a string.

An additional private `non-scoring-crosscheck.json` compares exact action counts
with the official team and player boxes: 147/147 checks match across offensive
and defensive rebounds, fouls, turnovers, assists, blocks and steals. Deadball
rebounds are excluded from counted rebound totals. These are checks of official
reference consistency, not measured predictions or independently verified film
attribution. They do not add fouls to the worker or expose hidden assists/steals.

## First timing and visible-event work

37 original-resolution inspection frames sample recording 0–360 seconds every
10 seconds, separately from the 18 full-game samples. Opening observations:

- At 80 seconds: first-half 19:17, score 0–0.
- At 100, 110, 120, 130, 140 and 150 seconds: virtually unchanged close view,
  first-half 19:08, score 0–0. These sparse observations indicate a freeze;
  they do not establish its exact start/end or exhaustively decode that interval.
- At 190–220 seconds: first-half 19:01, before Trine's first FT score.
- At 229–230 seconds: Trine's first point is displayed.
- At 320 seconds: first-half 18:08; at 330: 17:58. This short live interval
  supports approximately 1×, not a complete-file speed conclusion.

Two official makes have model-assisted visual context brackets, each with 19
half-second samples and frame hashes, in `opening-alignment-v1.json`:

- `table-8-row-5`: Cameron Awls FT, first-half 19:01. Release/flight and score
  change bracket 225.5–228.5 recording seconds. Camera changes during flight;
  no exact net-crossing time is claimed.
- `table-8-row-15`: Owen Varnado three, first-half 18:01. Corner release,
  airborne ball and rim/net aftermath bracket 324.5–327.0 seconds. A wide-to-close
  camera cut occurs during flight, so a single continuous image trajectory is
  not valid across that cut.

The other 66 scoring makes remain unreviewed for recording visibility. Neither
scoreboard matching nor official play-by-play alone proves a visible basket.

### Subsequent alignment checkpoint

The create-only `opening-alignment-v2.json` extends this to **seven** sampled
candidate sequences, retaining v1 unchanged. Added first-half references:
17:20 layup (377–379 recording seconds; release begins before dense window),
16:51 jumper (488–491), 16:18 dunk (521.5–524.5), 15:11 jumper
(719.5–723.5), and 14:26 three (763.5–768). These are model-assisted visual
context brackets, not exact make times or independently adjudicated labels.
All source-frame hashes were checked; 61 official makes remain without reviewed
visual context.

A separate `opening-scoreboard-brackets-v1.json` records the first **12** makes'
score-change brackets, including three distinct same-clock free throws. Five
of these have scoreboard-only evidence, not dense action inspection. Sixty
additional 10-second samples cover recording 370–960 seconds. Score graphics
can update after the physical basket: do not use the official game clock as an
exact frame-level label or count an aftermath camera cut as another basket.

Independent read-only review regenerated the reference byte-for-byte and
confirmed the 507 events, 68 makes, all 147 non-scoring checks, legitimate
same-clock free throws, screenshot hashes and string `00` preservation.
Normalized name equality remains source-name matching, not independent player
identity verification. No actionable intake discrepancy was found.

## Actual bounded detector pass and corrections

Prepared 16 source-bound, original-resolution unlabeled frames across both
halves, then ran the existing v4 checkpoint once locally with network denied
at the OS level and a 120-second wall limit. It completed in 27.691080 seconds.
Checkpoint hash:
`d009e6911b10ba08a027d870f7fee01d1deddbd4d8290b01a7f0ab85ce795660`.
Torch reported four intra-op threads and one inter-op; OpenCV reported eight
despite requesting one. No overall four-thread claim is made.

The frozen pass returned 154 draft boxes: 13 ball, 116 player, 16 referee, nine
rim. These are output counts, not precision/recall. CPU still-image preprocessing
is not demonstrated production GPU/video equivalence.

Concrete, visually inspected detector failures:

1. Recording 325 seconds: a clearly visible airborne basketball in the close
   broadcast angle, but the detector returns zero boxes. Added a separate
   model-assisted ball draft at source-pixel bounds `[911,341,993,431]`.
2. Recording 224 seconds: ball candidate `p6` is a forearm/wrist below the score
   graphic, while candidate `p4` covers the real held basketball. Rejected `p6`
   and retained `p4`; no confidence threshold was changed to hide the error.

`ball-review-ledger-v1.json` binds these decisions to exact source frames and
prediction bytes. `editable-drafts-v1.json` remains partial model-assisted
predictions, not approved annotations. Other boxes are not silently certified.
Neither this work nor reference reconciliation changes checkpoint weights or
establishes a box-score accuracy gain. No paid training/cloud run occurred.

The subsequent `ball-review-ledger-v2.json` preserves v1 and covers all 13
original ball candidates: 12 retained, one rejected, plus the separately added
missed ball. Candidate crops and full-frame overlays were inspected. The 13
resulting ball drafts are not a recall denominator: frames with no prediction
were not exhaustively adjudicated, other classes remain incomplete, and no
human completeness approval or detector-accuracy percentage is asserted.

## Verification and next model work

### Free-throw context checkpoint

`opening-alignment-v3.json` preserves v2 and expands the visual-context inventory
from seven to **12 of 68 official makes**; 56 remain unreviewed. The five added
sequences contain 95 native-resolution half-second frames, with eight earlier
frames added for Trine's release that preceded its scoreboard-change window.
All 103 new frame hashes and reference/source bindings were checked. No new
detector pass, paid run, training, or source modification was needed.

Added first-half context brackets, in recording seconds:

| Official reference | Context bracket | Observed context |
| --- | --- | --- |
| `table-8-row-26` | 404.5–407.5 | Jersey 3 FT gather/release, camera cut, inbound; score 5 to 6 |
| `table-8-row-42` | 468.0–471.5 | Jersey 4 FT release/follow-through; rim outside close view; score 1 to 2 later |
| `table-8-row-86` | 852.0–854.5 | Jersey 1 first FT context; score 15 to 16 later |
| `table-8-row-87` | 865.0–867.5 | Jersey 1 second FT context; score 16 to 17 later |
| `table-8-row-90` | 880.5–883.0 | Jersey 1 third FT context and transition; score 17 to 18 later |

The last three are **separate attempts at the same official 13:45 clock**.
The earlier Trine release illustrates why the scoreboard-change window cannot
serve as the shot timestamp. These remain model-assisted candidate sequences,
not exact net-crossing labels, independently verified player identities, or a
complete-window benchmark. Camera cuts obscure portions of ball flight; one
close shot never shows the rim. Reference outcomes and visible jersey text are
recorded separately rather than silently calling official names visual truth.

The create-only evidence manifests are under `free-throw-context-02/` and
`free-throw-prefix-02/`. The five new v3 entries use intake-root-relative frame
paths; the seven copied v2 entries preserve their earlier manifest convention.
No old alignment revision or official reference was edited.

### Misses, rebounds and turnover context

`opening-possession-alignment-v1.json` adds **seven non-scoring reference
contexts** from three sampled sequences (63 unique native-resolution frames):

| Official reference | Recording context | Candidate action |
| --- | --- | --- |
| `table-8-row-2` | 32.5–35.0 | Calvin opening missed jumper |
| `table-8-row-3` | 35.0–36.5 | Trine defensive rebound and transition |
| `table-8-row-6` | 252.0–254.5 | Trine missed second FT |
| `table-8-row-7` | 254.5–256.0 | Calvin defensive rebound; white jersey 23 visible afterward |
| `table-8-row-8` | 260.0–262.0 | Calvin transition layup miss, crowded left-basket action |
| `table-8-row-9` | 261.5–263.5 | Trine defensive rebound and transition |
| `table-8-row-10` | 283.5–285.0 | Trine loses control; Calvin transitions with ball |

These are **model-assisted context candidates**, not certified event truth or
an exhaustive reviewed interval. Half-second samples and camera cuts do not
resolve every touch; especially the transition layup/rebound is crowded at the
frame edge. Brackets may overlap rather than inventing separate exact times.
Official player names and reference outcomes remain separate from visual
identity evidence. No assist/steal UI exposure or foul-detector support is
implied. Existing source frames, reference rows and earlier revisions remain
unchanged. The separate `possession-context-01/manifest.json` binds every new
frame to its source timestamp and hash.

### Additional object-review checkpoint

`player-review-02/` contains 28 non-ball decisions from frames 007, 012 and 015;
see `calvin_trine_player_review_20261229.md`. A subsequent solo pass inspected
full-frame all-box overlays for 006, 008, 009, 010, 011, 013 and 014, plus an
unscaled native crop of the baseline person in frame 013. Frame 011 has no
non-ball candidates; its previously added ball remains inherited evidence.

`player-review-03/ledger-player-v1.json` binds **66 new non-ball decisions**:
59 retain, four reject, three uncertain. Explicit rejections remove two views
of a maroon-vested sideline coach (008/p14 and 009/p6), basket support/padding
(013/p2), and a spectator wearing a number-44 hoodie (013/p7). A narrow left-edge
fragment (006/p6), mixed foreground box (013/p6), and gray-clad baseline person
(013/p8) remain uncertain. No unsupported referee relabel was invented.

The create-only combined ledger inherits ball-v2 and the completed player-v1
pass, then adds these decisions: **108 total actions** (96 retain, six reject,
one resize, four uncertain, one added ball). This accounts for 107 of 154
original candidates, plus the added ball. At that checkpoint, **47 original
non-ball candidates in six other frames still lacked an explicit review**.
The completed solo pass below supplies those decisions; earlier interrupted
review derivatives were not silently treated as decisions.
All resulting tasks remain partial model-assisted predictions, not approved
annotations or a training-ready export. Retain means approximate visible-object
support, not exhaustive missed-object review or pixel-perfect boundaries.

The separate later-alignment report `calvin_trine_later_alignment_20261229.md`
records nine further scoreboard brackets, bringing the inventory to 21 of 68.
These nine are scoreboard-only, not additional independently visible baskets.
The first twelve visual-context candidates and seven non-scoring contexts
remain separate inventories; neither is a measured accuracy percentage.

### Complete original-candidate inventory, not complete training labels

The subsequent solo pass inspected all six remaining all-box frames (000–005)
and native crops of the foreground arm and missed officials. New create-only
`player-review-04/` artifacts inherit review-03 without changing it. All **154
original candidates now have explicit decisions**: 140 retain, seven reject,
two resize and five uncertain. Four additions (the earlier ball plus three
missed officials) bring the ledger to 158 actions and the editable draft to
151 boxes across 16 frames. This is candidate bookkeeping, not detector recall.

The new rejection is frame 001/p9: the same far-side official is already
labeled referee p10, not a second player. Frame 005/p3 now extends to the
image bottom to include visible portions below the score graphic. The mixed
white-player/dark-guard box 003/p9 remains uncertain. Approximate visible-only
referee additions cover the near and left officials in 000 and far official
in 003. No hidden anatomy is reconstructed. Missed rims in 000/001 and the
occluded baseline official in 003 remain open completeness work; a rim-only
versus rim-plus-net labeling convention has not been certified.

Both new ledgers pass source/frame/prediction binding checks. All tasks remain
model-assisted predictions with no annotations, human-completeness approval,
or all-classes approval. **No training export or retraining is authorized by
these counts.** The original frozen predictions and all older review revisions
remain unchanged. Later-alignment `SHA256SUMS` also passes read-only verification;
the recorded source stat still matches, without another full-film hash read.

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools ml/.venv/bin/python -m unittest \
  ml.tools.test_sidearm_reference ml.tools.test_recording_intake \
  ml.tools.test_recording_tasks ml.tools.test_recording_prelabels \
  ml.tools.test_recording_review -q
```

116 combined intake/event-evaluation tests pass with OS-level network denial.
Source frames, original predictions and checkpoint remain
unchanged. Private artifacts are separate from committed source/documentation.

Next: align additional made/missed attempts and possession outcomes, explicitly
tag replays/freezes/camera changes, complete object boxes across selected frames,
and independently review label completeness before another training experiment.
Use the large-ball miss and forearm false positive as training failure examples,
not reasons to force aggregate predictions toward the official score.

### Missed-rim additions and warm-start preparation

The later solo `player-review-05/` revision inherits review-04 unchanged and
adds two visibly missed rims, in frames 000 and 001. Original full-frame
context and unscaled native crops were inspected; the new approximate
source-pixel rectangles are `[369,114,449,138]`. Unscaled crop overlays were
checked afterward. These are ring-localizing drafts, not independently
approved exact metal boundaries; the lower hanging net/backboard/support
are not the intended target. Consistency with all nine original rim drafts
still requires boundary-policy review.

The create-only `rim-evidence-v1.json` binds crop hashes and crop origins;
`ledger-combined-v1.json` revalidates all original frame/task/prediction
bindings. There are now **160 actions**: decisions for 154 original candidates
plus six additions. The editable draft has **153 boxes** (13 ball, 110 player,
19 referee, 11 rim). All five original uncertain cases remain uncertain;
there are still no annotations or human-completeness/all-classes approval.
This closes two known missed-object drafts, not full-frame completeness.
No detector pass, source overwrite, training export or retraining ran.

Separate preparation now supports verified v4 warm-start initialization for
the next bounded training experiment; see `basketball_warm_start_20261229.md`.
The actual v4 source passed local architecture/finite checks with 606 tensors
and unchanged bytes. These compatibility checks and additional drafts are
not a measured improvement in box-score accuracy. Label approval, actual
billing verification and a genuinely independent evaluation remain gates.
