# Calvin–Trine returned frame review: December 30

**Latest status:** The user answered **yes** to the two presented correction
previews. Both transcriptions are now accepted. The final private export contains
**12 reviewed training frames and 112 boxes: 79 players, 15 referees, 8 rims and
10 balls**. Nothing remains pending in this 12-frame packet. The four separately
excluded original frames remain excluded. This is label readiness, not evidence
of a trained model or improved box-score accuracy.

## Human review received

Inspected all 12 returned full-frame overlays and all six focus images from the
December 30 packet. The user explicitly says checkmarks mean the frame is good,
and identifies two missing-object additions as a small player-arm fragment and
a barely visible ball. This supersedes the earlier statement that no full-frame
human review had been received; it does not approve unrelated or excluded data.

The returned folder was copied into a private, create-only evidence snapshot.
Its receipt binds all 33 returned files to the originally delivered ZIP. All
12 original frame images remain byte-identical. The returned overlays and focus
images contain the marks; the unchanged JSON template was not treated as a
reason to ignore the user's explicit review.

## Accepted and corrected

- Accepted checkmarked full frames 000, 001, 002, 003, 004, 005, 009, 010,
  012 and 013. Their existing rectangle geometry is unchanged.
- Focus 003 says `ref`, confirming the proposed baseline official. Its hoop
  circle refers to the existing rim, not a second rim to add.
- Focus 010 says `ref`, confirming the clipped edge official. The checked
  rim proposals for 010 and 014 accept the narrower ring-region convention.
- Focus 013 says `player`, confirming the separate foreground dark player.
- Frame 011 circles missed foreground player arms. Added one source-pixel
  rectangle `[1461, 980, 1740, 1168]`, not one identity per arm.
- Frame 014 contains a tiny mark beside the overlapping players, also marked
  in its focus image. The user confirmed the proposed ball rectangle
  `[913, 180, 940, 210]`. The freehand focus loops were not independently
  converted into an explicit referee-class approval.

The last two rectangles were initially assistant transcriptions from freehand
marks, withheld until the user confirmed the displayed crops. That confirmation
has now been received and recorded against the exact preview hashes, rectangle
identities, class labels and source-pixel coordinates. The earlier ten-frame
export is preserved unchanged. Frames 006, 007, 008 and 015 remain excluded for the
previously documented ambiguity/obscuration reasons.

## Private outputs and checks

Under `ml/data/intake/calvin-trine-recording-20261229/`:

- `human-return-12/`: immutable returned-file snapshot and receipt.
- `player-review-13/`: inherited decisions plus the two new object proposals,
  a separate human-review receipt, and two cropped correction previews.
- `player-review-13/human-reviewed-annotations-v1.json`: only the ten accepted
  frames, with actual human review evidence and no inherited model scores.
- `player-review-13/reviewed-ten-export/`: validated COCO/YOLO export containing
  **10 training frames and 96 boxes: 68 players, 13 referees, 7 rims, 8 balls**.
  Export task IDs are local to this snapshot; check identity collisions when
  merging with another dataset.
- `player-review-14/confirmation-receipt-v1.json`: the subsequent affirmative
  answer, question context, parent receipt/draft hashes and confirmed previews.
- `player-review-14/human-reviewed-annotations-v1.json`: all 12 accepted frames;
  the earlier ten annotations are preserved and the two confirmed frames added.
- `player-review-14/reviewed-twelve-export/`: final COCO/YOLO export containing
  the 12 frames and 112 boxes listed above, with zero evaluation frames.

The existing partial-review functions still produce unapproved editable drafts.
Approval exists only in the separate human receipt/annotation snapshots, now
covering the 12 reviewed packet frames. No generic review/export safety contract
was relaxed, and excluded frames or separate near-rim drafts were not approved.

`verify_human_return_13.py` checks the delivered ZIP, packet-to-parent decision
and plan bindings, every returned receipt hash, correction inventory, accepted /
pending / excluded separation, annotation source bytes, all export manifest
hashes, exact counts and empty evaluation split. It passes with network denied.
The review/download/prelabel/export and make-rule suites also pass:
**115 tests**, with network denied and bytecode writes disabled.

`confirm_human_return_14.py` first reruns that parent verification, then validates
the confirmed rectangle coordinates against the preserved draft, disjointness
from excluded frames, original source bytes, all new export manifest hashes,
exact image/box/class counts, an empty evaluation split and its final inventory.
It passes with network denied; the same 115 tests pass after confirmation.

Private frames, labels, receipts, scripts and the exported dataset stay ignored;
they are not pushed to GitHub. This export has **zero evaluation frames** and
is not a launchable standalone training dataset. Before a paid run, combine
approved training data with genuinely game-disjoint evaluation data, validate
the combined provenance/IDs and run trainer preflight. Calvin–Trine remains
exposed training/development material, never an untouched-game accuracy test.

No training, inference, new film decoding or model promotion occurred in this
returned-review pass. No box-score accuracy gain is claimed. The approved first
experiment remains bounded to $5–$10, not the account's $29 billing limit.
