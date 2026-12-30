# Mitty 3784.9 point-value audit — 2026-12-29

**Update:** the final section adds subsequently authorized bounded silent film
extraction and visual review. The earlier sections preserve the numeric-only
audit and its then-applicable limitations; their no-decode statements describe
that first phase, not the follow-up.

## Scope and conclusion

Read-only audit of the December 29 scoring baselines, existing numeric track/cache
artifacts, label provenance, and classifier source. No detector/model inference,
film decoding, network, training, evaluator CLI, artifact rewrites, threshold
changes, or code fixes. The only new artifact is this document. Existing image
sheets were not visually adjudicated in this pass.

**Confirmed:** both current baseline artifacts classify the uniquely matched
3784.9 attempt as a three using a game-average arc and a rounded +2.3-foot margin.
The current label says two. **Not established:** that this label is independently
correct for the original attempt, or which visual/geometry component is wrong.
There is a concrete label-association concern: a later distinct putback at 3785.8
is documented in an earlier film review, while the scoreboard supplies only a
subsequent Valley +2. Do not tune the classifier to this label before separating
those two attempts and checking the original shooter's last floor contact.

## Exact saved prediction and provenance

Sources: `ml/data/experiments/scoring-baseline-20261229-{a,b}/events.json` and
their `run.json` files; `ml/docs/scoring_baseline_20261229.md`.

The target event is identical in runs a and b:

| Field | Saved value |
| --- | --- |
| Event | shot, t=3784.9 (63:04.9), team=valley, second half, left basket |
| Point value | shot_type=fg3, point_value_source=model |
| Make | made=false, make_t=null, evidence=0 |
| Takeoff proxy | take=3783.2 (63:03.2), shooter_track=11302, jersey=Valley |
| Geometry | margin=2.3, arc_source=game average |
| Derived chart output | court_x=-22.1, court_y=0.8, zone=corner_three_left |
| Confidence | total=0.8; attempt=0.83, make=0.8, team=0.94, free_throw=0.95, shot_type=0.85 |
| Rim at attempt | [619, 207, 684, 234] |
| Detection scores | ball_score=0.846, rim_score=0.806 |

Both runs record track SHA-256
`0994d981e6b5247ed58ca0a091ec1dafdd02d356071938e4526f3de34d19926a`;
the current `valley-vs-archbishop-mitty.v4.json` matches that hash. Current
`ml/tools/three_point.py` matches run b's SHA-256
`6d68f67e0a5ce88001ccb2382a1e13b5ec7ff776938df877ac5f672e91b351d5`.
Run a records a different classifier source hash; its target event nevertheless
matches b exactly. Run manifests record film size/mtime, not a verified film
hash. Neither run saves the fitted ellipse, selected foot coordinates, or
per-frame line response in its published event detail, so the complete current
image-to-arc computation cannot be independently reconstructed from these
event JSON files alone.

Read-only timestamp matching found exactly one event at the label's existing
one-decimal key `3784.9` in each baseline. All 31 resolved Mitty label keys have
exactly one matching event. This establishes mechanical matching, not physical
attempt identity or correctness of those labels.

## Track-only reproduction of the selection chain

Bounded numeric calls to `ball_path`, `team_groups`, `find_takeoff` and supporting
helpers on the saved tracks, without opening a capture, establish:

- Tracks are 10 fps, image size 1920×1080. Team-group voting gives Valley=0,
  Opponent=1. Track 11302 is group 0 and spans 3775.3–3786.2.
- Backward ball tracing returns 23 observations spanning 3784.9–3782.2, with
  missing sampled observations. The local apex is 3784.3 at (402.0, 83.5).
- Gather selection reaches 3783.4 at ball center (173.15, 563.5); `holder`
  selects track 11302. The release-holder check also returns 11302, at 3783.7,
  so it does not replace the gather shooter. This is box-overlap evidence,
  not a visually verified physical release time.
- `last_with` returns 3783.7, only 0.3 seconds after the gather; the 0.5-second
  drive branch is not taken.
- `feet_of` searches backward from gather+0.2=3783.6 and picks the lowest
  box bottom among its initial five samples, giving take=3783.2,
  shooter_box=[105, 481, 230, 735], feet=[167.8, 734.8],
  rim_at_take=[612, 194, 684, 229], shooter_from="ball at the gather".
  These equal the target's older saved geometry fields. Box-bottom midpoint
  is a proxy; it does not identify either shoe or prove last floor contact.

`three_point._classify` maps feet using the rim transform and compares their
radial distance to the fitted arc. It first tries a masked own-frame line
refinement; `arc_source=game average` means that refinement returned no accepted
radius, not that the painted line was proven absent. Possible rejection paths
include insufficient in-frame ray coverage or no qualifying thin line run;
the baseline does not retain which path occurred.

The rule is `margin = 19.75 * (r_feet / r_arc - 1)` and three iff the unrounded
margin exceeds 0.5. A saved margin of 2.3 is clearly on the three side of that
rule; this is not a rounding-boundary error. The saved ratio is approximately
1.116 (rounded-margin approximation, not recovered exact geometry).
`shot_type_confidence` calculates 0.55 + 0.4×2.3/3, rounded to 0.85, with the
game-average cap of 0.85. Overall confidence is the minimum of event parts,
0.8. These are heuristic scores, not independent accuracy measurements.
`court_spot` and `zone_of` use the classified distance/value, so their corner
three output is not separate corroboration.

## Historical caches are diagnostic, not the current arc

For the same timestamp/shooter/take/feet, existing caches disagree on margin:

| Saved artifact under `ml/data/tracks/` | Points | Margin | Arc source |
| --- | --- | --- | --- |
| valley-vs-archbishop-mitty.v4.threes.json | 3 | +3.5 | own frame |
| valley-vs-archbishop-mitty.v4.threes_eval.json | 3 | +13.5 | game average |
| December 29 runs a and b | 3 | +2.3 | game average |

The historical eval cache also saves line_at=[362.9, 639.2] and its own fitted
ellipses. Neither those ellipses nor that line location should be substituted
for the current runs' unsaved arc. The differences show changed geometry
outputs, not independently measured improvement. The classifier's historical
module description calls a Mitty 63:05 corner shooter "on the line" and says it
reads roughly three feet outside; this supports a prior visual concern but is
not a timestamped shoe-level annotation with preserved adjudication provenance.

## Is the two-point target weak or ambiguous?

`ml/data/labels/three_point_truth.json` explicitly contains `mitty["3784.9"]=2`,
not `?`. Its only provenance is global: "made shots: score bug change after the
make; misses: by eye on zoom sheets". No per-label release frame, shoe location,
reviewer, uncertainty, or mapping to an individual scoreboard change is saved.

The old `.shots.json` and `.split.json` classify this original attempt as made
with make_t=3786.4. The old `.threes*` caches inherit that make flag. In contrast,
both current baselines call it a miss and retain a second Valley attempt at
3785.8, classified two, also called a miss, with take=3785.4. A miss prediction
alone cannot invalidate a point-value label: misses can be labeled by location.
The issue here is whether a made-shot scoreboard label was attached to the
earlier miss rather than the later scoring attempt.

Concrete independent provenance concern:

- `ml/data/labels/score_changes.json` records Valley +2 to 28, last old score
  seen at 3788.0 and new score first seen at 3789.07. Those are observation
  times, not the exact basket time, and do not distinguish the earlier release
  from the putback.
- `ml/docs/points_accuracy.md` explicitly reports a film-visible distinct Mitty
  putback at 3785.8. Its row for the 3789.07 score says the previous evaluator
  associated 3784.9, with the separate putback now found but still called miss.
  It also warns that nearby-attempt associations are not physical truth.

Therefore the numeric target is unambiguous as a stored value, but **weak at
the physical attempt-association/provenance layer**. It may still be correct
if the original shooter touched the line, as the historical module description
suggests. The available numeric artifacts cannot settle that. Preserve the
existing label and the reported 30/31 development result; describe the one
case as an unresolved disagreement rather than a certified geometry failure.
Both current events are misses, so changing their point values alone would
not repair the baseline's scored-points deficit.

## Smallest next visual evidence request

No new visuals were decoded here. Request native-resolution evidence in two
stages rather than another full-film run:

1. **Geometry first: 3783.0–3783.9 (63:03.0–63:03.9), inclusive.** Preserve
   native frame cadence around final floor contact, rather than only the
   10-fps detector samples. Include both shoes of track 11302, the nearby
   painted arc/corner segment, and the rim or a paired full-frame reference.
   Mark the actual last floor-contact frame and whether either shoe touches
   the line. Compare with the saved proxy at 3783.2 and ball-overlap release
   evidence at 3783.7. This is the smallest justified initial window, not a
   guarantee the true last contact is visible; expand earlier if necessary.
2. **Only if adjudicating label association: extend through 3786.6** to follow
   the initial flight/rim interaction and distinct 3785.8 putback. Add just
   scoreboard observations at 3788.0 and 3789.07 (or a short 3788.0–3789.1
   overlay window) to anchor the +2, without using that delayed delta to
   label the original release. Existing private review sheets under
   `ml/data/labels/points_accuracy_2026_11_11/` may supply this evidence before
   any new decode, but their relevant panels were not inspected here.

If shoes are occluded or a frame is missing, record unresolved rather than
force two/three. Only after physical identity and last contact are resolved
should work isolate foot-proxy timing versus rim normalization/arc placement
versus local-line refinement failure. No general code defect was demonstrated
by this bounded audit; no code change or one-label threshold tuning is justified.

## Authorized visual follow-up: 19 silent native-resolution frames

Subsequent permission allowed create-only output under
`ml/data/experiments/mitty-3784-visual-20261229/`. Extracted 19 full 1920×1080
PNG frames at nominal times 3783.0, 3783.2, …, 3786.6 using ffmpeg `-an`,
`-n` (no overwrite), and every sixth decoded frame from the reported 30-fps
source. No audio file, model inference, network, or production/label change.
The directory's `provenance.json` records the exact command and baseline
provenance. Source size and nanosecond mtime match the baseline manifest;
the film itself still has no verified full-content hash. Individual original
presentation timestamps were not retained, so times below are nominal seek/
cadence times, not independent PTS measurements.

Inspected native-resolution frames 01–05, 11–13, 15, 18, and 19 directly.
No generated annotations, crops, or classifier overlays were used to determine
what the images show.

| Frame / nominal time | Direct visual observation |
| --- | --- |
| 02 / 3783.2 | Blue corner shooter, visible jersey 10, holds the ball high; both light-blue shoes and the nearby dark three-point line are visible. The shoes appear on the outside (near-camera) side of the line. This is the cached takeoff-proxy time, not demonstrated final floor contact. |
| 03 / 3783.4 | Same shooter has lowered the ball and flexed the legs; shoes and nearby line remain visible. No affirmative shoe-on-line contact is established by this frame. |
| 04 / 3783.6 | Shooter raises the ball into the shooting motion. Shoes are close enough to the projected line that a precise last-contact decision needs the intervening native-cadence frames, not bounding-box bottoms. |
| 05 / 3783.8 | Shooter is visibly airborne, releasing the corner shot. Airborne shoe projection cannot establish floor-contact position. |
| 11 / 3785.0 | Ball is at the rim after the corner flight. Near-side official has one arm raised; that gesture is supporting context only, not an independently adjudicated point-value label. |
| 12 / 3785.2 | Ball is back away from the rim toward a different blue player near the basket. |
| 13 / 3785.4 | That player controls the ball near the basket, establishing a distinct possession/gather after the corner attempt. |
| 15 / 3785.8 | Different blue player jumps and extends the ball toward the rim for a separate close-range putback. |
| 18 / 3786.4 and 19 / 3786.6 | Ball is visibly in the net area, then below the net after the putback; this sequence supports the putback going through. The score overlay still shows Valley 26 within this bounded window; its delayed update is outside the permitted extraction. |

### Revised assessment

The initial corner attempt visibly misses and is followed by a distinct
close-range putback. This directly corroborates the earlier audit's physical
attempt-separation concern, rather than relying only on a cached evaluator
association. The later +2 scoreboard record is consistent with the putback;
it must not be used alone to label the initial corner attempt as worth two.

At the selected 3783.2 proxy frame the shoes appear outside the line, making
the baseline three plausible and the historical "on the line" description
unconfirmed by this inspection. However, the selected frame is roughly
0.4–0.6 seconds before the sampled airborne release, and the 0.2-second
sampling skips five of every six native frames. This pass therefore **does not
certify the exact final shoe contact or replace the original target with three**.
The physical miss/putback separation is much stronger evidence than the exact
last-contact judgment at this cadence.

No demonstrated geometry bug or justification for threshold adjustment emerges.
The actionable finding is to review label-to-attempt attribution before treating
3784.9 as a verified classification failure. The current prediction of a miss
for the later putback is a separate make-detection concern; no make-rule change
is proposed from this visual sequence alone.

### Smallest remaining evidence gap

If an exact two/three adjudication is required, request a separately authorized
native-30-fps shoe/line sequence only over approximately **3783.5–3783.8**,
including the final grounded and first airborne frames. This follow-up did not
extract those extra frames: its entire extraction budget remained 19 frames
over the authorized 3783.0–3786.6 interval. No further context window is needed
to establish the existence of the distinct putback. A delayed scoreboard-update
review is optional corroboration, not a substitute for last-contact evidence.

## Native-contact and missed-putback diagnosis follow-up

### Native-contact inspection

With subsequent authorization, extracted **10 additional silent full-resolution
frames**, nominally 3783.5–3783.8 at the source's reported 30 fps, into the new
private `mitty-3784-visual-20261229/native-contact/` subdirectory. Its own
`provenance.json` records the command and inherited baseline source provenance;
earlier outputs were not overwritten. Inspected frames 01, 05, 06, 07, and 08
(nominally 3783.500, .633, .667, .700, .733).

Both shoes remain visible outside the nearby line during the final leg extension
in frames 05–06; frame 07 is around the transition to lift and frame 08 shows
clearer lift. There is no observed forward step onto the line in this inspected
sequence. This is stronger visual support for an original three-point attempt
than the earlier 0.2-second samples, not support for forcing the label to two.
The exact sole-to-floor separation is somewhat blurred at lift, so do not claim
sub-frame timing, measured clearance, or official adjudication. No truth value
was overwritten and no development accuracy count was revised.

### Which make guard rejects the distinct 3785.8 putback?

**Demonstrated cause:** the first *detected* below-net ball occurs after a
two-sample detection gap. By then its normalized horizontal offset is 0.3923
rim widths, beyond `NET_EXIT_X=0.35`. All other main make-acceptance guards pass.
Neither attempt segmentation nor the dead-ball veto causes this false miss.

Bounded numeric reproduction used cached v4 frames **3778.0–3795.0** (171
frames at 10 fps), with the full document's ceiling-line value held fixed at
0.13111111111111112. Instrumented `shots.decide` in memory to copy the incoming
path and raw result; no source, cache, or classifier constants were changed.
The bounded slice is not claimed as a full-game replay; its target timestamp,
rim, ball/rim confidence, and raw miss agree with the baseline. Capturing the
miss directly inside `decide` establishes it occurs before postprocessing.
`shots.py` SHA-256 is
`609fb49ff2923cbd599fb690255b2b8db79cc1605c1fe6bcd21faa40756ef0d9`, matching
both baseline manifests.

`find_shots` splits the initial miss on `returning_above_rim` at 3785.8 and
opens the putback, with rim=[599,184,676,218], ball_score=0.819,
rim_score=0.808. It decides the putback at observed_until=3787.4. The raw result
is made=false, evidence=0, no make_t. The worker later publishes that same miss
as a Valley FG2. Raw detector-rule confidence (0.65) and worker composite
confidence (0.8) are separate heuristics, not contradictory make evidence.

The retained putback path, expressed exactly as `rim_units` normalizes each
ball center against that same frame's rim (values rounded here):

| Time | Horizontal / rim width | Vertical / rim-box height |
| --- | ---: | ---: |
| 3785.8 | +0.37468 | +0.12985 |
| 3785.9 | +0.17507 | -0.44801 |
| 3786.0 | -0.05510 | -0.73548 |
| 3786.1 | -0.05634 | -0.71107 |
| 3786.2 | -0.01506 | -0.33992 |
| 3786.3 | +0.09475 | +0.69580 |
| 3786.4 | +0.16243 | +1.37418 |
| 3786.5 | no ball detection | rim detection retained |
| 3786.6 | no ball detection | rim detection retained |
| 3786.7 | +0.39229 | +3.13324 |
| 3786.8 | +0.50951 | +4.37537 |
| 3786.9 | +0.55108 | +5.49267 |
| 3787.3 | +0.41779 | +6.89504 |
| 3787.4 | +0.33288 | +6.10831 |

The raw cached box lists at 3786.5 and 3786.6 contain **no class-0 ball boxes
at all**, not merely balls removed by `MIN_BALL`. Rims are present with scores
0.829 and 0.844. The original visual frames at 3786.4/3786.6 show net passage,
but those intervening image observations are not available to this numeric
make classifier: it only reads detector tracks.

At the first below-net sample, 3786.7, `shots.py:434`–435 evaluates:

| Main guard | Result |
| --- | --- |
| Last above-rim point within OVER_RIM_X=1.0 | pass: 3786.2, x=-0.01506 |
| Drop duration <=1.5 seconds | pass: 0.5 seconds |
| Exit vertical <=5.5 | pass: 3.13324 |
| Intermediate points within SIDE_X=0.6 | pass |
| Exit horizontal <=NET_EXIT_X=0.35 | **fail: abs(x)=0.3922872340** |
| No subsequent pop above rim in 0.4 seconds | pass |
| No sideways change >EXIT_DRIFT=0.6 in 0.3 seconds | pass |

The first-exit loop then breaks at `shots.py:445`. Later detected points in this
path are also too far sideways or too low to satisfy the main exit criteria;
simply removing that break is not an established fix for this event.

Both fallback paths also reject it:

- **Lost-in-net fallback (`shots.py:441`):** previous detection at 3786.4 has
  y=1.37418, outside its allowed [-1.5,1.2]. The nominal 0.3-second gap also
  evaluates to 0.29999999999972715, below `LOST_GAP=0.3`. The height condition
  independently fails: fixing timestamp tolerance alone would not recover it.
- **Terminal disappearance fallback (`shots.py:447`–458):** centered in-net
  candidates at 3786.3 and 3786.4 are followed by detections after 0.1 and
  approximately 0.3 seconds, respectively, not the required 0.5 seconds.
  It cannot credit an actual short occlusion followed by visible exit.

### Generalizable regression and bounded fix recommendation

An unchanged-rule synthetic sampling probe reproduces the mechanism without
this game's timestamps or pixel coordinates. Feed `decide` these normalized
`(time,x,y)` points using a fixed 100-pixel-wide, 20-pixel-high rim:

```text
(0.0, 0.000, -0.30)
(0.1, 0.100,  0.70)
(0.2, 0.160,  1.37)
(0.3, 0.230,  1.95)
(0.4, 0.310,  2.54)
(0.5, 0.392,  3.13)
(0.6, 0.510,  4.37)
```

With all samples, the current rule returns made=true. Remove only the two
samples at 0.3 and 0.4, leaving the same underlying synthetic trajectory, and
it returns made=false. This demonstrates **missing-sample sensitivity**, not
that every such sparse trajectory is necessarily a real make.

For the actual cached pair at 3786.4/3786.7, a diagnostic linear interpolation
in normalized rim coordinates crosses `UNDER_NET=1.6` at approximately
3786.438512 with x=0.191937. Inserting only that hypothetical crossing into a
normalized copy of the actual path makes the unchanged `decide` return
made=true, evidence=3. This is a counterfactual numerical probe, **not an
observed detection or new ground truth**. No interpolated point was written
into the track cache.

Recommended next work, before a production change:

1. Add a regression for a short, bracketed in-net-to-below-net occlusion,
   paired with its densely sampled equivalent. Existing `test_makes.py`
   covers clean drops, rim-outs, upward bounces, long disappearance and quick
   putback segmentation, but not this short occlusion/late-first-exit case.
2. Evaluate a **bounded crossing-based candidate**: for a short observed gap
   bracketing UNDER_NET with a descending, basket-consistent trajectory,
   assess lateral centering at the crossing rather than solely at the first
   delayed below-net detection. Retain the above-rim, side-excursion,
   time-window, later-pop and drift vetoes; do not increase NET_EXIT_X just
   enough to accept this example. Preserve explicit interpolated provenance.
3. Require paired negative controls: rim-out passing near center before
   sideways escape, bounce-back, hand-held/upward ball, switched ball/rim,
   long gaps, changing rim geometry, and a short gap that crosses too far
   sideways. A straight interpolation can invent passage through the basket;
   no broad precision/recall improvement is established by this one case.
4. Keep any timestamp-boundary tolerance regression separate from the
   basketball acceptance rule. It is a real numeric boundary effect here,
   but not the sole make-rejection cause.

This is an actionable make-recall mechanism with a synthetic reproduction,
not authorization to ship a one-case correction. Report recommendation first;
no production fix, new test file, truth revision, or threshold change was made.
