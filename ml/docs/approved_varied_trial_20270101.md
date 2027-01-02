# Approved varied-frame experiment — January 1, 2027

## Scope and label provenance

The user approved all eight full frames in the delivered
`AIM-8-Varied-Frames-Dec30.zip`, except two missing players circled in screenshots:
the foreground white-uniform player in frame 00 and the baseline navy number 10
in frame 04. The focus crops were also approved. This is not approval of unrelated
historical labels or a claim of model accuracy.

The delivered ZIP is bound by SHA-256
`2a97a6267295e572e38464b0dd2362a018924ad3b5f6eb62667e59e602aa1f38`.
The private preparation script verifies its CRC, unique members, original images,
regenerated viewing JPEGs, source-bound draft ledger and source hashes before
applying the corrections. The two screenshots are hashed in the approval receipt.
Circles identify objects, not precise rectangles: the assistant traced visible
source-image extents, without inventing hidden bodies. Source-pixel additions:

| Frame | Recording seconds | Class | Left, top, right, bottom |
|---|---:|---|---|
| 00 | 225.5 | player | 1330, 942, 1557, 1168 |
| 04 | 489.5 | player | 142, 211, 267, 458 |

Other approved boxes are unchanged, including the previously proposed focus
corrections. Native overlays were inspected after applying the two additions.

## Immutable training inputs

Private root: `ml/data/experiments/calvin-trine-varied-approved-20270101/`.

- `human-approval.json`: scoped approval, screenshot and packet hashes, boundary provenance.
- `human-reviewed-annotations.json`: completed annotations, not model predictions.
- `reviewed-eight-export/`: eight reviewed training images with 70 annotations:
  50 players, six balls, eight referees and six rims.
- `dataset/`: **790 training images / 8,788 annotations**; **44 validation images /
  585 annotations**. All inherited images/annotations remain unchanged, including
  the five previously approved referee removals. Validation is byte-identical.
- `verification.json`: manifest/trainer preflight, ID remapping and preservation checks.
- `prepare_approved_varied_20270101.py`: reproducible create-only preparation script;
  run with `PYTHONPATH=ml/tools:.` in the existing ML environment.

New image hashes were checked against both inherited splits before merging.
The game remains exposed training/development material, not an untouched test game.
Legacy label completeness is not retroactively established by these eight reviews.

## Precommitted bounded experiment

Run G: `calvin-trine-v4-varied-lr01-seed17-20270101-g`.
Initialize from original v4, not failed trial F; keep settings identical to E/F:
two epochs, batch four, learning-rate scale 0.1, seed 17, one L4, 900-second
timeout, two CPU cores, 8 GiB, zero retries and one container. Only the eight
approved training frames are added relative to F's input snapshot. Training size
and ordering necessarily change; this is not a guarantee of deterministic isolation.

The existing $5–$10 experimental allowance applies; the $29 account cap is not a
spending target. Check both December and January workspace billing at the month
boundary and verify no other active experimental job before launching. Workspace
snapshots are not finalized per-run accounting.

```sh
PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 \
PYTHONPATH=ml/tools:. ml/.venv/bin/python -B -u \
  ml/tools/run_budget_training_smoke.py \
  --name calvin-trine-v4-varied-lr01-seed17-20270101-g \
  --dataset ml/data/experiments/calvin-trine-varied-approved-20270101/dataset \
  --init-checkpoint ml/runs/v4/aim_yolox_m.pth \
  --learning-rate-scale 0.1 --seed 17 --launch
```

## Evaluation and promotion gates

Use the same frozen 44-image development evaluation, original validation paths,
source hashes, 960-pixel CPU float32 input, YOLOX ValTransform, NMS 0.45,
IoU 0.5 and fixed class cutoffs as E/F. Compare against actual v4 initialization,
then E/F, checking matched annotation identities as well as aggregate counts.
Unmatched predictions are not independently proven false positives.

Measure the newly approved eight images separately as **training fit**, never
validation. Recheck earlier approved populations when useful. If candidate results
justify it, run the unchanged worker on the existing immutable eight-second
video-only diagnostic, keeping tracking and event rules fixed. Do not inject
official scoring labels into inference or lower gates to force the known basket.

No production weights, model thresholds or scoring rules change automatically.
No full-game scoring, jersey identity, two/three-point, rebound, turnover or foul
accuracy is established by a short detector experiment. Private images, user
screenshots, labels, checkpoints and account receipts remain gitignored.

## Completed training and cost receipts

Run G completed. Export SHA-256:
`45f0935c6d1f49ac6b604dacf105881dc65e285b148dc2ce123521273e16d051`
(101,520,126 bytes). The training evaluator's best COCO AP was
`0.8056171818422405`; this is a different metric from the fixed-cutoff counts below.
The ephemeral app `ap-xsRhUtvYATs9myll9ylB9x` stopped with zero tasks.

January workspace metered snapshots changed from $0.03648732 to $0.14648732;
reported billed cost was zero in both. December's separately checked snapshot
was $0.96753049 metered, zero billed. These are workspace snapshots with delayed
metering/credits, not a final exact experiment bill. G used a single paid call;
a separately preregistered duration trial follows below.

## Fixed-cutoff development results

Each cell is **matched annotations / unmatched predictions**, not independently
adjudicated true/false detections. Identical validation bytes, source inventories,
class cutoffs, checkpoint initialization and evaluation protocol were verified.

| Class | Labels | Original v4 | Corrected E | Near-rim F | Varied G |
|---|---:|---:|---:|---:|---:|
| Ball | 27 | 21 / 0 | 22 / 1 | 21 / 1 | 22 / 1 |
| Player | 408 | 382 / 32 | 382 / 34 | 382 / 33 | 384 / 33 |
| Referee | 108 | 100 / 7 | 101 / 14 | 101 / 14 | 101 / 16 |
| Rim | 42 | 42 / 0 | 42 / 0 | 42 / 0 | 42 / 0 |

Source-bound native crops were inspected for all changed matched identities:

- G recovers ball annotation 402, a visible ball held by an official (score 0.241).
- Player annotations 238, 373 and 514 gain matches; 264 loses a match. The first
  two gains include geometry/duplicate-box effects on already detected people;
  do not describe all three as newly discovered players. Annotation 514 gains a
  tighter separate player box; the lost 264 shows a real maroon-uniform player.
- Three spatially new unmatched referee predictions appear, while one older
  unmatched location disappears. Native inspection finds two visible officials
  and one white-uniform player incorrectly predicted as referee. This explains
  why unmatched counts cannot be treated uniformly as false positives. Validation
  labels remain untouched; these are assistant inspection notes, not new truth.
- Referee/rim matched annotation identities are unchanged from F.

Evidence: `controlled-comparison.json`, `validation-error-review/`,
`additional-error-review/` and their source-bound scripts in the private root.

## Training-fit results, explicitly not validation

On the eight newly reviewed frames:

| Class | Labels | v4 matched / unmatched | F matched / unmatched | G matched / unmatched |
|---|---:|---:|---:|---:|
| Ball | 6 | 5 / 1 | 6 / 1 | 6 / 1 |
| Player | 50 | 48 / 7 | 48 / 6 | 49 / 4 |
| Referee | 8 | 8 / 0 | 8 / 0 | 8 / 0 |
| Rim | 6 | 3 / 0 | 4 / 1 | 5 / 0 |

**Both newly circled players now match with G**; neither matched with v4 or F.
However G loses the previously matched partly occluded player in frame 003
(annotation 12), and still misses the rim in frame 004. Neither is silently
removed from approved labels. This is improved fit on exposed training inputs,
not evidence of unseen-game accuracy.

On the earlier three approved near-rim training frames, G matches ball 2/3,
player 27/27, referee 6/6 and rim 2/3, with one unmatched player. On the earlier
twelve approved frames, G matches ball 9/10, player 75/79, referee 13/15 and
rim 6/8, with respectively 1, 5, 0 and 1 unmatched predictions.

The fit/worker scripts request four PyTorch intra-op threads, one inter-op and
one OpenCV thread. OpenCV reports eight despite that request; no strict
four-total-thread inference claim is made.

## Actual worker replay and current decision

The immutable eight-second video-only clip (recording seconds 403–411), SHA-256
`10a5ba0eaff038a84f7df829329209ef132de299ee644f7c2d7b940c84f13d66`,
was replayed with actual CPU worker preprocessing, ByteTrack, 10 FPS and batch 2.
All 80 observations completed in 110.13 seconds. G still yields one raw attempt
at clip second 3.5 (`made=false`, evidence zero), dropped as `dead_ball`, and
**zero published events**. Official reference context was not passed to inference.

Cached replay confirms the remaining bottlenecks: pre-shot median strong-player
count is two against the unchanged minimum five, due to the broadcast close-up;
rim observations are missing at 3.7–3.9 while ball detections exist. The retained
path jumps from 3.6 to 4.0, resuming with the ball already sideways below the rim.
Earlier E/F diagnostics exhibit the same general failure. G's detector gains do
not recover this known scoring event or prove a box-score accuracy gain.

**Decision: keep production unchanged.** G is a useful experimental candidate,
not a promoted model. In addition to mixed detector errors, end-to-end scoring,
identities and non-scoring events remain unvalidated.

## Next bounded diagnostic

Test **20-FPS sampling only** on the same immutable clip/checkpoint, with 160 real
observations and a 300-second CPU limit. Hypothesis: denser source observations
may recover the short transit without interpolating a make or loosening gates.
All thresholds, event rules and model weights remain fixed. This is a selected
development ablation, not a production sampling change or independent evaluation.
**Invalid as a denser-source sampling test:** inspection of the input extraction
command and probe revealed that the reused immutable clip was already filtered
to **10 FPS / 80 frames**. Asking the worker for 20 FPS duplicated observations;
it did not recover additional source frames. The artifact completed 160 worker
observations in **178.61 seconds** and still
returns the same raw attempt (`made=false`, evidence zero), one dead-ball drop
and zero published events, but **cannot establish whether denser source sampling
helps**. Original artifacts/receipts remain intact, with an explicit corrective
`sampling20-invalidation.json`. The previous assertion that the extra observations
were new real frames is withdrawn. Detector training, fixed validation, training
fit and the 10-FPS replay are unaffected.

A replacement comparison verifies the original 21.4 GB recording's full SHA-256,
extracts a fresh video-only lossless clip **without an FPS filter**, checks its
native-rate frame count, then runs 10/20-FPS controls from that same clip under a
480-second local limit. Native recording freezes can still create duplicates;
no uniqueness or exact original-PTS claim is implied. The corrected comparison
is now complete, as described below.

## Corrected native-source result and experimental gate diagnostic

The fresh lossless, video-only clip contains **480 frames at 60 FPS**, with no
FPS filter in extraction. Both controls use this same clip and G checkpoint,
actual worker preprocessing/ByteTrack, batch two and unchanged decision rules.
They completed within the 480-second CPU bound (347.51 seconds total):

- At 10 FPS, the raw attempt at 3.5 remains `made=false`, evidence zero.
- At 20 FPS, the raw attempt at 3.45 becomes `made=true`, evidence one, with
  `make_t=3.95`. Denser sampling recovers the raw make on this selected sequence.
- **Both default worker runs still publish zero events:** the pre-shot player
  count gate rejects the shot as dead ball. Neither result changes production.

An experimental, cached-track shadow tests whether rim visibility can bound the
player-count window after a broadcast close-up. It activates only when the
original count fails, after at least one second without a rim followed by at
least half a second of continuous rim visibility. The minimum five players is
unchanged. This is a hypothesis, not proof that a view is live gameplay.

The corrected `view-window-shadow-v2` replay passes five synthetic controls and
leaves **all classifications unchanged** on cached Mitty, Riordan and
Menlo-Atherton games. On the native-source G 20-FPS clip it retains the previously
dropped attempt. A separate real `build_events` probe using that experimental
helper emits one made free throw for Calvin (`valley`), one point, confidence
0.62, and **no player number**. The v1 shadow mislabeled returned dropped
classifications as retained; v2 explicitly counts only FG/FT classifications.
Use v2 counts, not v1 counts.

This single exposed positive does not establish false-positive precision,
camera-cut detection, unseen-game accuracy, or correct full-game totals. Replay
equivalence on old caches is not validation of newly admitted cases. The
production sampling rate and gate remain unchanged. Before adoption, test
independently labeled live shots, dead balls, replays, warmups, and partial views.

## Player attribution: separate unresolved bottleneck

`worker/shot_events.py` currently emits `player_number=None`; detector fine-tuning
alone cannot produce correct player point totals. The existing offline number
reader is not integrated into that worker path. Do not infer jerseys from track
IDs, expected scorers, rosters, or official totals.

Eight source-bound native torso crops have been delivered in
`AIM-8-Jersey-Readability-Checks-Jan1.zip`, separately from the approved box review.
At preparation they awaited human numbers, `UNREADABLE`, or `NOT A PLAYER`;
the subsequent human review is recorded below. A local CPU baseline of the existing number reader
passes its existing 0.85 cutoff on only one crop; without reviewed truth, this
is not an accuracy measurement or a calibrated confidence guarantee. A crop
read also does not prove an identity across an entire track.

### Human jersey review received

The user confirmed crop 01 as **5**, 04 as **10**, 05 as **23**, and 06 as **0**.
Crops 02, 03, 07 and 08 are **unreadable**. Tentative guesses for 07/08 are
explicitly excluded: their number fields remain null. Unreadability is an
approved readability assessment, not an approved jersey number or a new number
class. Zero is a valid reviewed number, not missing data.

The original packet, unreviewed template, and pre-review baseline are preserved.
The private create-only `record_jersey_review.py` verifies their hashes and crop
source records, writes a separate `human-reviewed-jerseys/review.json`, and copies
only the four readable, byte-identical crops into a training-candidate manifest.
No checkpoint, production code, number threshold or track identity is changed.
No training is launched using this review alone.

The frozen reader baseline compared with this selected human review:

| Crop | Human number | Existing top prediction | Score | Accepted at existing 0.85 cutoff |
|---|---|---|---:|---|
| 01 | 5 | 24 | 0.185 | No |
| 04 | 10 | 10 | 0.628 | No |
| 05 | 23 | 20 | 0.816 | No |
| 06 | 0 | 0 | 0.999 | Yes |

On these four readable crops, raw top-one matches are **2/4**; only **1/4** has
an accepted read, which is correct on that one crop. All four human-unreadable
crops are rejected by the existing threshold. Their true numbers remain unknown,
so no number-accuracy claim is made about them. These are selected crops from
two already exposed frames, not independent games or a representative accuracy
estimate. Scores are not calibrated correctness probabilities.

`jersey-human-review-verification.json` binds the separate review, candidate
copies, report and recording script. These four crops are now development
evidence: if used in training, do not later count them as untouched evaluation.
The immediate priorities are collecting diverse source-bound readable crops,
reserving independent evaluation, and validating temporal/team attribution.
Lowering the cutoff just to accept crop 04 would also risk accepting the wrong
read on crop 05; do not tune a global threshold to this tiny packet.

After recording the review, all **75 existing jersey contract regressions** pass
across prediction, training integrity, timebase, candidate/report/crop/evidence
and group integrity modules, with socket connections and DNS denied. These are
software contract checks, not additional measured jersey-reading accuracy.

## Final verification

196 offline review/export/trainer/warm-start/evaluation tests and 32 make-rule
tests pass with socket connections, DNS and connection helpers denied.
`final-verification.json` recomputes all four development evaluations, all three
new-frame model fits and G's earlier three/twelve-frame fits; checks original and
copied dataset manifests, inherited labels, screenshot and packet hashes, the
unchanged v4 checkpoint, both worker replay manifests and exact observation grids.
It verified bytes and worker grids, **not independence of decoded source frames**;
the sampling interpretation is corrected by the invalidation receipt above.
The new checkpoint has **606 finite architecture-compatible tensors**.
The separate create-only `followup-verification.json` rechecks the duration
checkpoint and comparison, H training fit, native sampling inputs and grids,
v2 shadow inputs, worker probe, jersey baseline provenance, and the CRC/hash of
the delivered jersey packet. It does not reinterpret the invalid cached 20-FPS
probe as independent frames or establish real-game accuracy.
Footage, annotations, checkpoints and billing receipts remain private and
gitignored. A separately preregistered duration trial follows in
`ml/docs/varied_duration_trial_20270101.md`; G itself is not promoted.
