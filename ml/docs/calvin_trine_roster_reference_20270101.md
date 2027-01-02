# Calvin–Trine roster and evaluation evidence — January 1

## Supplied rosters are suitable and already represented

The two new user screenshots list ten Trine players and nine Calvin players.
Every jersey/name pair matches the previously stored official reference after
whitespace/case normalization. No reference redownload, new box score or roster
request is needed. The private `roster-reference-audit-20270101` directory binds
both screenshot originals, copied evidence, parser sources and existing inputs
by SHA-256. The official HTML regenerates the stored reference exactly.

Existing reference evidence includes 507 play-by-play actions, 68 scoring makes,
reconciled player shooting/point totals, and 147 matching non-scoring reference
checks. These are checks of reference consistency, not model accuracy. The new
combined review ledger preserves all 68 scoring makes, 21 existing scoreboard
change brackets, and 12 existing candidate visual-context sequences. Forty-seven
makes still lack a scoreboard bracket. No exact event time, player identity or
visible-basket truth is invented for any ledger row. Game clocks do not define
a global recording-time transform in a recording with freezes and edits.

## Jersey reference handling

`ml/tools/jersey_reference.py` provides an offline team-scoped lookup, used by the
private consolidation script. Display padding normalizes `05` to `5`; **`0` and
`00` remain different**. Invalid numbers and duplicate normalized player
identities are rejected. A missing team or missing match abstains; a lookup is
reference context, not an inference of visual identity. The helper does not
change the existing reader, roster-filter thresholds, worker or model weights.

The human-readable crop 06 is labeled `0`, but neither supplied roster contains
`0`; Calvin has `00`. Keep the human pixel reading unchanged, preserve the
conflict, and do not assign Uchenna Egekeze or silently rewrite the label. The
earlier four-crop candidate manifest remains immutable historical evidence;
future training must account for this unresolved discrepancy before treating
that crop as a verified game identity. Numbers 5 and 23 occur on both teams,
so a readable number alone cannot assign a player. Crop 04's 10 occurs only on
Trine, but roster uniqueness alone still does not verify a track identity.

No screenshot, private player label, recording or checkpoint is committed.

## Next bounded diagnostic — preregistered before execution

The existing native-source 20-FPS G diagnostic recovers a raw made free throw,
but the default gate drops it. Its experimental rim-view window retains it.
One selected positive is insufficient to validate that rule.

Run G at 20 FPS on two additional native-rate, video-only eight-second clips:
recording 100–108 (previously sampled stopped close-up) and 485–493 (existing
candidate jumper context). These are exposed development cases, not untouched
holdout examples or independently adjudicated action labels. The close-up
control does not prove all negative scenes are safe; the candidate context
does not make every prediction in its interval correct.

Use CPU float32, batch two, unchanged model/thresholds/team hints and actual
worker detection/tracking. From each identical track document, compare default
publication with the already source-bound v2 experimental helper. Extract video
without an FPS filter; count frames before inference. No official scorer, point
total, game clock or roster is supplied to either inference path. Disable
possession extraction for this shot-only diagnostic. Cap the full local job at
600 seconds with no automatic retry or paid GPU. No production change follows
automatically. Record partial artifacts honestly if the bound is exhausted.

## Completed controls and current limitations

The two local controls completed within the 600-second cap, in 425.48 seconds
including original-source hashing, native video-only extraction, probing and
worker inference. Both clips contain 480 native frames and produce 160 worker
observations at 20 FPS. Original-source size/mtime and all bound inputs were
checked afterward. OpenCV reports eight threads despite requesting one; no
strict total-thread claim is made. No cloud GPU, deployment or training ran.

- Recording 100–108: zero raw attempts and zero events under both default and
  experimental gates. One stopped close-up is not a precision estimate.
- Recording 485–493: one raw made attempt at clip second 3.7, make time 4.55,
  evidence eight. Both default and experimental paths emit the same made
  `fg_unknown` event for `opponent`, with no player number. No film was supplied
  to the geometry classifier, so the unresolved two/three value is expected in
  this particular shot-only protocol, not proof of a failed geometry fit.
- The existing visual-context association for this interval refers to Calvin's
  first-half 16:51 made jumper, `table-8-row-45` (Trevin Winkle, #01). The
  `opponent` output disagrees with that development reference. Keep this as an
  explicit team-attribution diagnostic; do not silently correct the prediction
  from the official scorer. Independent visual player identity is still absent.

These controls do not disprove the experimental free-throw recovery, but do
show why that recovery is not sufficient for deployment: default/shadow team
attribution and full scoring/identity validation remain open. The experimental
gate changes neither result on these two clips. Production remains unchanged.

## Number-reader training coverage audit

The current extractor yields 3,736 Mitty and 3,527 Riordan OCR-derived training
crops. Their current label distribution includes 908 `0` labels and **zero `00`
labels**, plus 455 `5`, 519 `10` and 48 `23` crops. This is a current-extraction
audit, not a historical training receipt for `all.pth`; its actual historical
training distribution cannot be established from those files. OCR-derived
labels are not independently reviewed truth, and a number is not a player ID.

This finding motivates human-reviewed double-zero and domain-diverse examples,
not collapsing Calvin's `00` to `0` or lowering confidence thresholds. A new
12-crop native-pixel review packet was prepared from ten previously box-reviewed
frames, selected by box geometry rather than predictions or official scorers.
Its number labels are unreviewed, and none is trained or used as a player
identity. The previous eight-crop answers remain unchanged. Correlated images
from the same recording must not become an independent holdout claim.

## Verification

37 offline reference/jersey-prediction tests pass with connections and DNS
forbidden. The new roster helper has 11 synthetic test methods, including
padding, zero/double-zero distinctions, missing teams, duplicate identities,
abstention and non-mutation. Private source-bound receipts preserve the
consolidated ledger, extracted-label audit, worker controls and new review ZIP.
Passing contract tests is not measured basketball accuracy.
