# Calvin–Hope editable candidate corrections — December 28, 2026

## Scope and actual result

Model-assisted category inspection now covers all **336 original candidates**
on the 28 prepared training/development frames: **314 retain, 15 reject,
5 uncertain, 2 relabel**. This is not independent human adjudication, verified
box geometry, full-frame completeness, precision/recall, or box-score accuracy.
It does not establish that every real object has a box. No training ran and
the checkpoint is unchanged.

The earlier 11 rejected ball candidates remain rejected. Additional rejects
are an off-court bench player in frame 025, duplicate referee-as-player boxes
in frames 004 and 008, and a basket support detected as a player in frame 014.
Two player candidates in frames 012 and 016 are instead referee candidates;
their original geometry is preserved but their inherited class confidence is
removed. Original scores and rectangles remain in the immutable review ledger.

Five uncertain player regions remain in the editable output: frame 010 p9,
013 p10, 025 p10, 026 p9 and 027 p6. They involve edge fragments, overlap,
possible duplicates or mixed-person extents. They are not silently deleted.
Frame 025 also needs full-frame inspection for a separate orange player that
does not have an unambiguous individual box. No automatic missing box was added.

## Private evidence and edited drafts

Under `ml/data/intake/calvin-hope-recording-20261228/`:

- `combined-decisions-v4.json`: explicit decisions tied to original predictions.
- `combined-review-ledger-v4.json`: original rectangles, frame/source bindings,
  decision reasons and partial-review status.
- `editable-drafts-v4.json`: **321 remaining predictions**, not annotations.
- `player-review-1.jpg` through `player-review-10.jpg`, rim/referee sheets and
  original frames: inspection evidence, not independently approved labels.

The edited package keeps unreviewed/uncertain boxes and removes only explicit
rejects. Relabels accept only a different supported class; confidence is not
invented for the new class. All tasks remain explicitly incomplete for training.
The provenance hash is SHA-256 of canonical JSON serialization of the ledger,
not its pretty-printed file bytes. Previous artifacts remain unchanged.

Rebuild with **new** destination paths:

```sh
ROOT=ml/data/intake/calvin-hope-recording-20261228
ml/.venv/bin/python ml/tools/recording_review.py \
  "$ROOT/annotation-batch-01" "$ROOT/v4-drafts-01" \
  "$ROOT/combined-decisions-v4.json" /new/path/ledger.json \
  --draft-output /new/path/editable-drafts.json
```

Both outputs refuse existing paths. Two-file publication is not atomic: an
output/storage failure can leave only the ledger. Neither output is training
truth, and no live labeling service is modified.

## Next accuracy gate

Independently adjudicate all object extents and missing objects at full
resolution, explicitly resolve the five uncertain regions, and verify class
completeness before dataset export. Keep this entire game in development;
do not split its frames into final evaluation. Compare retrained weights on
separate games and report event precision/recall, player attribution and box-score
errors, not just detector loss. The current official scoring references do not
prove that the edited 2× recording contains every scoring event.

## Verification

Twenty synthetic review-tool tests pass, including raw-byte preservation,
unreviewed-box preservation, invalid relabel rejection, confidence removal and
output-path safety. Independent read-only synthetic review found no actionable
defect. No additional inference, decoding, paid compute or training was needed.
