# Post-shot track switches and team attribution — January 1

## Demonstrated failure

The cached candidate-G 20-FPS recording-485–493 diagnostic emits a made attempt
at clip second 3.7 for `opponent`. Its shooter lookup returns track 13, with its
most recent qualifying holder observation at 3.6. Direct visual inspection of
the native clip shows that this track follows a white-uniform shooter, then
switches onto a navy-uniform player after the shot. This is an observed tracking
identity switch, not an independently verified jersey-number identification.

The track's whole-clip median Lab color is `[91, 139, 133]`, assigned to the dark
cluster. The shot rules use that track-level group for the earlier shooter and
basket vote. Later observations therefore contaminate an earlier team call.
The separate development context associates this interval with a Calvin made
jumper; that official context was not supplied to detection or attribution.

This is not evidence that detector fine-tuning alone will fix scoring. Identity
continuity and the evidence used to map tracks to teams are separate bottlenecks.

## Bounded experiment, not a deployed correction

`ml/tools/temporal_track_colors.py` is an **offline-only diagnostic**. It compares
only unique samples in an inclusive two-second window ending at a specified
holder observation. It retains the existing half-brightness feature and
quarter-cluster-gap abstention margin, requires five samples, and rejects
invalid times/colors. Frozen centers still use whole-clip evidence, so this is
not a fully causal pipeline or a persistent-player identity algorithm.

The private replay uses the actual worker decoder, original frame raster,
cached rounded boxes, existing torso sampler and original color centers. It
instruments only the existing shooter function's return value to expose its
selected observation time, and verifies the returned track against the actual
function. No detector inference, training, official scorer, roster filtering,
cloud GPU or production change occurs.

- Jumper: 18 pre-holder samples yield median `[119.5, 141, 134]`, which **abstains**.
  The whole-track dark classification is not supported by these local samples,
  but they do not establish a reliable white classification either. Raised arms,
  overlapping players and the fixed torso crop remain potential confounders.
- Known free-throw control: the selected holder track has just one observation
  at/before the chosen holder time. It also abstains; the original default gate
  continues to drop the free throw. No claim of preserved FT publication follows.
- Both clips decode to their original 160 observations. The replay finishes in
  about eight seconds locally and verifies source/input hashes afterward.

**Important negative result:** replacing just the jumper track group with
`unsure` changes actual `build_events` output from `opponent` to `valley`, but
only because zero basket votes default to first-half left and lower the team
confidence from 0.62 to 0.5. That is an arbitrary fallback matching this reference,
**not successful team recognition**. Do not count it as a corrected prediction.

## Tests and reproducibility

Run synthetic controls from the repository root:

```sh
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -B -m unittest \
  ml.tools.test_temporal_track_colors -v
```

Tests reproduce whole-track color contamination on a synthetic identity switch;
verify future-sample exclusion, both stable groups, in-window ambiguity,
inclusive bounds, minimum support, order independence, non-mutation, duplicate
rejection, and invalid-data handling. They establish diagnostic correctness,
not basketball accuracy, calibration or tracking improvement.

Private evidence is under the gitignored
`ml/data/experiments/calvin-trine-varied-approved-20270101/` directory:

- `audit_temporal_colors.py`: bounded, network-denied replay; requires the local
  existing clip/track artifacts and `PYTHONPATH=.`. It refuses to overwrite its
  output directory. The first invocation without that path failed before output
  creation; the corrected invocation completed successfully.
- `temporal-color-diagnostic/`: both reports, per-observation colors, original
  and shadow events, source snapshots, hash manifest and result receipt.

Cached boxes are rounded whereas original torso sampling used full-precision
boxes; recomputed colors need not exactly reproduce original track medians.
Private footage, screenshots and labels are not committed.

## Next acceptance gates

Do not promote a new team rule or tracker based on this single exposed clip.
First build a reviewed short track-continuity set with occlusions, crossings,
raised-arm shots and both teams. Measure identity switches and time-local team
coverage separately from event detection. A production change also needs an
explicit unavailable-team contract: `unsure` must not silently turn into an
apparently recovered correct team through a default basket vote. Preserve the
known FT and stopped-play controls and test full-game propagation before rollout.
