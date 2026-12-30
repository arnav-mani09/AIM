# Calvin–Trine actionable label review — 2026-12-29

## What is ready

The local, read-only packet is at:

`ml/data/intake/calvin-trine-recording-20261229/human-review-packet-01/index.html`

Open that file directly in a browser; it requires no server, login, or internet.
It contains all **16 frames**, the current **153 draft boxes**, unchanged
original JPEG links, and **five native-resolution uncertainty crops**.
The page escapes review notes and uses no external resources or scripts.
Copies of original JPEGs retain their exact bytes. Overlays are separate PNGs.

The generator reconstructs the ledger from original decisions and source-bound
drafts rather than trusting an unverified editable export. It checks every frame
hash, source/task/prediction bindings, and decoded frame dimensions before
creating an output directory. Existing packets cannot be replaced. The inventory
hashes every generated asset; the template binds the source recording, package,
original predictions, and decisions. It does not rehash the complete recording.

Nothing here is an approved annotation or a training export. The editable tasks
remain predictions, and both human-completeness/all-classes flags remain false.
No detector inference, film decoding, training, cloud run, or model replacement
was performed to build this packet.

## Specific review requests

1. Review questions 1–5, using the full-frame original to disambiguate context.
   Reply using the frame/box ID: keep, reject, corrected class/bounds, or still
   uncertain. A screenshot with a marked correction is also useful.
2. Inspect **every frame** for missing objects, duplicate people, wrong classes,
   and incorrect boundaries. Resolving five questions alone does **not** complete
   annotation approval. The JSON template has per-frame missing-object and
   boundary-correction fields; it is a notes template, not an automatic importer.
3. Review the separate rim-boundary sheet and frame-014 overlap evidence below.
   No guessed hidden body extent or automatically inferred completeness is used.

No more footage is required for these steps. Before another paid training run,
verify actual spend against the previously authorized $5–$10 first-experiment
budget. A billing screenshot or confirmed remaining dollar amount is sufficient;
no credential sharing is necessary. Preparing data locally does not require it.

## Additional visual audit

Private evidence is under:

`ml/data/intake/calvin-trine-recording-20261229/completeness-audit-01/`

- `rim-boundary-sheet.png`: **11 current rim drafts**, each also available as
  separate native-resolution original and overlay crops. The two newly added
  rim drafts exclude most hanging net, whereas several inherited drafts include
  substantially more net. This inconsistency is visible; it is not evidence for
  a particular annotation convention or measured detection error. Agree a
  consistent convention before treating these examples as complete labels, and
  check compatibility with existing training annotations and downstream geometry.
- `frame014-two-player-overlap.png`: source crop `[860,100,1140,500]` from
  `recording-014.jpg` at recording **718 seconds**. A white-uniformed player is
  visible behind blue #5, but a single current player box (`p9`) covers this
  encounter. The crop shows distinct uniformed people, not merely a coach or
  spectator. Separating their visible extents needs review. No second training
  rectangle or hidden body geometry was invented.
- `audit.json`: source/frame hashes, existing rectangle ID, crop origins,
  unresolved status, and limitations. The script and asset inventory are retained
  alongside it. The four contact-sheet sweep images used for triage remain in
  `/tmp/aim-label-sweep-0.jpg` through `/tmp/aim-label-sweep-3.jpg`.

The contact-sheet sweep covered all 16 frames at reduced display size. The
frame-014 overlap and 11 rim crops were then inspected at source crop resolution.
This is **not** exhaustive native-resolution missed-object review, independent
human approval, a new recall denominator, or a measured model-accuracy gain.
The current review-05 drafts and every prior revision remain unchanged.

## Reproduction and validation

From the repository root, use a **new** output directory:

```sh
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -B -m ml.tools.recording_review_packet \
  --package ml/data/intake/calvin-trine-recording-20261229/annotation-batch-01 \
  --drafts ml/data/intake/calvin-trine-recording-20261229/detector-drafts-01 \
  --decisions ml/data/intake/calvin-trine-recording-20261229/player-review-05/decisions-combined-v1.json \
  --frames-root ml/data/frames \
  --output ml/data/intake/calvin-trine-recording-20261229/human-review-packet-NEW
```

Seven new synthetic tests cover original-byte preservation, native crop sizes,
asset inventory hashes, escaped notes, unchanged approval status, source mutation,
decoded dimension mismatch, output overwrite rejection, and CLI wiring.
The focused review/prelabel/packet run passes **40 tests**. The combined
warm-start/training-contract/budget-launcher/exporter/review suite passes
**155 tests** with OS-level network denial. Training calls in those tests are
mocked; printed mock upload/launch messages do not represent cloud activity.

These are correctness and review-readiness checks, not basketball accuracy.
Useful training still depends on completed, consistently reviewed labels;
untouched-game evaluation and player/event ground truth remain separate gates.
