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

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools ml/.venv/bin/python -m unittest \
  ml.tools.test_sidearm_reference ml.tools.test_recording_intake \
  ml.tools.test_recording_tasks ml.tools.test_recording_prelabels \
  ml.tools.test_recording_review -q
```

58 offline tests pass. Source frames, original predictions and checkpoint remain
unchanged. Private artifacts are separate from committed source/documentation.

Next: align additional made/missed attempts and possession outcomes, explicitly
tag replays/freezes/camera changes, complete object boxes across selected frames,
and independently review label completeness before another training experiment.
Use the large-ball miss and forearm false positive as training failure examples,
not reasons to force aggregate predictions toward the official score.
