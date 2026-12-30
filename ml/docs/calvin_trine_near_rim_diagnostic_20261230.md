# Calvin–Trine near-rim detector diagnostic, December 30

## What changed

Resumed solo from the saved December 29 review checkpoint. Completed native
visual identity inspection of the two existing airborne-control frames and
examined three intermediate recording times around the same free throw.
This is targeted training-data curation, not a new trained model or a
box-score accuracy evaluation.

Private artifacts remain under the gitignored directory
`ml/data/intake/calvin-trine-recording-20261229/`. Footage, screenshots,
frames, predictions, review scripts and labels are not committed.

### Existing airborne controls

`airborne-review-04/` binds decisions to all 27 original candidates in
`detector-drafts-02/`. Native full-frame context and overlapping-player crops
support retaining the identities of 26 candidate objects. The remaining
candidate, `airborne-406000.jpg` / `p13`, encloses bare wood floor, not a
player; it is rejected. Retained draft counts are 18 players, four officials,
two balls and two rims. Original predictions and all other rectangle
dictionaries remain unchanged.

Retaining identity is not exact geometry approval. In particular, overlapping
body boundaries and the rim-versus-hanging-net convention remain unresolved.
The ledger remains model-assisted and partial, with both human review flags
false. No annotations or export approval were manufactured.

### Three intermediate near-rim frames

Existing cached frames at 406.5 and 407.0 recording seconds bracket the ball's
passage through the basket rather than sampling it. Extracted exactly three
additional stills at requested recording times 406.6, 406.7 and 406.8 seconds,
with video-only FFmpeg commands, two requested decoder/encoder threads and
30-second per-command timeouts. The complete recording hash was checked
against the permission-recorded intake before extraction, and its inode,
size and modification time were unchanged afterward. No audio was extracted.

`annotation-near-rim-04/` retains the original development game ID and train
split. It does not create an independent game or a holdout. Timestamps are
requested recording seek times, not independently measured broadcaster PTS
or game-clock synchronization.

Ran the existing draft tool on exactly these three frames, network-denied,
CPU-only, with unchanged v4 checkpoint and cutoffs:

- Ball cutoff: 0.20; rim cutoff: 0.50.
- 406.6: visible approach ball detected at 0.829; rim detected at 0.709.
- 406.7: source crop shows a blurred ball emerging through the net; neither
  ball nor rim is emitted at the existing cutoffs.
- 406.8: visible below-net ball detected at 0.872; no rim is emitted despite
  the basket remaining visible.

The 37 emitted boxes include 28 player, six referee, two ball and one rim
candidates. The pass took 6.07 seconds against a 45-second wall budget.
Torch reported four intra-op and one inter-op threads; OpenCV still reported
eight despite requesting one, so no total four-thread cap is claimed.
This uses still-image preprocessing, not a verified production GPU/video path.

`near-rim-review-05/` adds one **assistant-proposed** ball rectangle at
406.7, source bounds `[475,184,514,223]`, through the existing review ledger.
The native overlay was inspected after generation. Bounds remain approximate,
not human-approved. Every original emitted rectangle remains identical;
other player/referee boxes in this three-frame batch have not been visually
adjudicated. The two missing rim candidates are recorded as review gaps,
not filled with invented labels while the extent convention is unresolved.

## Why this is useful

This distinguishes a real net-transit candidate gap from the earlier clear
airborne-ball positive controls. The next label batch should include blurred
or net-overlapping ball visibility and changing net appearances, not only
isolated airborne balls. Preserve both successful neighboring controls when
comparing a future fine-tuned checkpoint.

It does **not** demonstrate that the full event pipeline misses this basket:
tracking and temporal logic may bridge these frame-level gaps. No event
replay, independent full-game evaluation, player attribution measurement or
foul/rebound/turnover accuracy improvement is claimed. Three selected adjacent
frames of one exposed event cannot establish general detection accuracy.
Do not lower production thresholds or substitute official totals for model
predictions to make this example pass.

## Subsequent native-still correction pass

After the six-example legacy rim-convention audit documented in
`calvin_trine_label_readiness_20261230.md`, all three full-frame draft overlays
and native overlap/rim crops were inspected. A new immutable private revision,
`near-rim-review-06/`, preserves the original predictions and adds these
assistant-only corrections:

| Frame | Draft change |
| --- | --- |
| 406.6 | Reject `p13`, a second box on the rear white-uniform player's head/upper torso already represented by `p9`. Preserve the separate overlapping players. |
| 406.6 | Resize rim `p12` to source bounds `[455,158,555,195]`, representing the ring/attachment region rather than most hanging net. |
| 406.7 | Add the independently visible rim region at `[455,158,555,195]`; retain revision 05's blurred-ball proposal unchanged. |
| 406.8 | Add the independently visible rim region at `[455,158,555,195]`; preserve the emitted ball and all other candidates. |

The new draft has **39 rectangles: 27 player, 6 referee, 3 ball and 3 rim**.
The reduction from ten to nine player candidates in 406.6 removes a duplicate,
not a distinct athlete. Nine visible proposed players is not a rule requiring
any particular on-screen count. No missing tenth player is invented.

Native source/proposed rim sheets and the corrected full-frame overlay were
visually inspected after generation. Both revision inventories and actual
ledger/editable-draft reconstructions verify; the raw prediction hash below
remains unchanged. All other existing rectangle dictionaries remain equal,
including both emitted balls and the previously added transit ball.

These are approximate assistant proposals, **not** complete-frame or geometry
approval. Rear-player occlusion boundaries and top-edge background fragments
still require final review; unmodified person boxes are not certified exact.
The existing 12-frame human packet is unchanged: these three additional frames
are a separate diagnostic revision, not silently added to the delivered ZIP.
No inference, video decoding, training, export, model promotion or threshold
change occurred during this correction pass.

## Evidence and verification

Checkpoint SHA-256 remains
`d009e6911b10ba08a027d870f7fee01d1deddbd4d8290b01a7f0ab85ce795660`.
New raw prediction SHA-256 is
`709902963f41396779cbf751558191a27442d715a5b66269ef4eedbe508260c4`.

Private create-only scripts preserve their own bytes with the artifacts:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. ml/.venv/bin/python -B \
  ml/data/intake/calvin-trine-recording-20261229/review_airborne_04.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. ml/.venv/bin/python -B \
  ml/data/intake/calvin-trine-recording-20261229/prepare_near_rim_04.py
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=. ml/.venv/bin/python -B \
  ml/data/intake/calvin-trine-recording-20261229/review_near_rim_05.py
```

These scripts refuse existing outputs; they are evidence of construction,
not commands to overwrite this completed revision. Both ledgers were built
and their editable tasks reconstructed using the existing implementation.
Assertions check the exact one-rejection and one-addition deltas, unchanged
source bindings, absent annotations and disabled human approval. The saved
inventories hash every review asset; source-frame and checkpoint hashes are
verified independently.

The existing offline review/prelabels/packet/download/exporter suite passes
**81 tests** with OS-level network denial. No paid training, GPU job, source
rewrite, production threshold/checkpoint change or deployment occurred.

## Next gate

Finish coherent missed-object and boundary review of the selected batch,
including a consistent rim/occlusion policy. Keep original ambiguous frame
006 excluded. Freeze genuinely reviewed labels before exporter validation
and the previously authorized $5–$10 v4 warm-start experiment. Use fixed
development comparisons and a separate untouched-game end-to-end test;
do not call these exposed examples a holdout.
