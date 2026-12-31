# Calvin–Trine label readiness: December 30

**Later update:** The returned marked packet has now been inspected, and the user
confirmed both new-object transcriptions. All 12 reviewed packet frames now have
a validated private training-only export containing 112 boxes. See
`calvin_trine_returned_review_20261230.md` for the exact scope. The earlier
unapproved counts below describe the packet before that returned human review.

## What changed

This is a label-preparation milestone, not a trained model or measured
box-score accuracy improvement. The game remains exposed training/development
material and must not become an untouched-game test set.

- Inspected six existing training rim labels, three each from Ontario and
  NoLimit, selected across the rim aspect-ratio range. These examples exclude
  most hanging net. The shot consumer normalizes vertical offsets by rim-box
  height, so including the full net would change its geometry. This limited
  inspection does not establish uniformity across the entire old dataset.
- Proposed ring/attachment-region resizes for original frames 008, 010 and
  014. No production thresholds or geometry algorithms changed.
- Inspected full-resolution draft overlays for all 15 previously selected
  frames and native crops for possible omissions. Proposed four missed
  people: baseline official in 003, clipped official in 010, a separate
  foreground dark-uniform player in 013, and an occluded official in 014.
- Did not label a suspected person in 001 as an official: the native crop
  did not support that interpretation. Spectators remain background.

All changes are assistant proposals, not new human approvals. The immutable
private chain is `player-review-08` → `player-review-09` (three resizes) →
`player-review-10` (four additions). Prior human screenshots and corrections
remain preserved, including corrections in frames excluded below.

## Conservative first batch

The latest `training-candidate-plan-v2.json` selects **12 frames and 110 draft
boxes: 78 player, 15 referee, 8 rim and 9 ball**. Four entire frames are excluded:

| Original frame | Reason |
| --- | --- |
| 006 | Original Question 2 remains an unresolved image-edge fragment. |
| 007 | A playback spinner obscures the lane/player region. |
| 008 | A newly inspected right-edge person fragment cannot be class-certified. |
| 015 | A different right-edge fragment cannot be class-certified. |

Excluding the whole frame prevents uncertain objects from silently becoming
training background negatives. No uncertain class is guessed. Frames 000 and
003 have no clearly resolved ball identified in this pass; they are not
human-certified ball-negative images. Every candidate's export approval and
the completeness/all-classes review flags remain **false**.

## Human review delivery

The delivered `AIM-Calvin-Trine-Review-12-Frames-Dec30.zip` contains 33 files:
12 unchanged original JPEGs, 12 full-resolution draft-overlay JPEGs, six native
focus sheets, plain-text instructions, review notes and hash bindings. No HTML,
server, account or label-file editing is required. Overlay JPEGs are viewing
copies, not training source images.

ZIP SHA-256:
`0dc8504649b2aa512e932ceb45f169e327cbfd0cdcd865260dadc644d9b53545`.

Open `START-HERE.txt`, compare `02-boxes` with `01-originals`, and return marked
corrections. For a fully checked frame requiring no changes, explicitly name
the original filename and say it was checked. Say unsure where necessary;
silence or reviewing one crop does not approve a full frame. No additional
footage, credentials or billing screenshot is needed for this review.

## Download-tool correctness fix

The reusable download guide incorrectly assumed five questions and 16 frames.
It now reports actual frame/question counts and, when there are no unresolved
questions, directs reviewers to existing full-frame folders rather than a
nonexistent question folder. Two new regressions failed before the fix.
Source binding, create-only output and label-approval controls are unchanged.

## Verification and limits

- Verified 56 inventory entries across revisions 08–10 and reconstructed all
  three ledgers/editable drafts using the actual review implementation.
- Confirmed revision 09 changes only three existing rectangles and revision 10
  adds only the four stated people, preserving all other rectangle dictionaries.
- Verified candidate counts, false approvals, ZIP CRC/hash, and exact original
  bytes for every delivered source frame. Original detector predictions and
  the v4 checkpoint retain their recorded hashes.
- Review/download/prelabel/export validation: **83 tests pass**, network denied:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools \
/usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' \
ml/.venv/bin/python -B -m unittest \
ml.tools.test_recording_review_download ml.tools.test_recording_review_packet \
ml.tools.test_recording_review ml.tools.test_recording_prelabels \
ml.tools.test_dataset_export -q
```

This rim/completeness pass used existing stills, not new video decoding or
detector inference. Earlier December 30 diagnostic inference is documented
separately in `calvin_trine_near_rim_diagnostic_20261230.md`. No paid training,
model promotion or training export occurred. Private images, labels, screenshot
receipts and packet scripts remain ignored and are not published to GitHub.

Before a bounded first training experiment: finish explicit human full-frame
review, resolve or exclude remaining doubtful geometry/classes, then pass the
existing exporter/trainer gates. Compare against frozen development inputs;
evaluate generalization on a genuinely separate game. The approved first-run
budget remains $5–$10, not the account's $29 billing limit.
