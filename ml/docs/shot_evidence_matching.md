# Offline shot-evidence joins

## Demonstrated failure

`player_stats.attribute` joined classified values/gather tracks to split shots
using a last-record-wins dictionary keyed by timestamps rounded to two decimals.
`insights.load_game` used the same join for player identity. Synthetic source
times 1.001 and 1.004 therefore collided: the first shot borrowed the second
shot's point value, gather evidence or high-confidence player number. This is
also unsafe for timestamps preserved at higher sampled frame rates.

Even at identical timestamps, neither join checked available team, FG/FT kind
or make/miss context. Stale or mismatched records could transfer a player from
the opposite team. Duplicate records made the output depend on their order.
Rejected identity records could also inform the team's roster-minutes mapping.

Nine initial regression methods reproduced nine assertion failures before the
fix, using constructed temporary JSON artifacts and no film or network. Log:
`/tmp/aim-shot-evidence-before.log`.

## Change

Both offline consumers now use `shot_evidence.ShotEvidenceIndex`:

- Match exact numeric timestamps without rounding or nearest-time substitution.
  Equivalent integer/float JSON numbers still match.
- Reject nonnumeric, boolean and nonfinite timestamps from associations.
- Check each available `team`, `kind` and `made` field against the target shot,
  including its type; an integer `1` is not evidence for boolean `made: true`.
- Accept only one context-compatible source record, and require that source
  to match exactly one target in the complete shot cohort. Conflicting or
  identical duplicates abstain in either direction instead of using ordering
  as identity evidence. Partial evidence cannot broadcast to multiple shots.
- A unique compatible record can be selected among same-time records belonging
  to other shot contexts. Context fields omitted by legacy artifacts remain
  supported, but cannot disambiguate competing records.
- Missing/ambiguous classification evidence remains unavailable. It does not
  become an inferred two. Missing/ambiguous identity remains unassigned with
  zero identity confidence. The existing fallback shooter-search rules remain
  unchanged and receive no rejected gather evidence.
- Only accepted identity joins contribute to the roster-minutes team mapping.
  The validated target supplies the team when legacy source metadata omits it.
  Contradictory group/team evidence leaves that group's mapping unavailable;
  it does not select the last encountered team.

This is offline-tool integration only. It changes neither worker event kinds nor
backend schemas, correction requirements, classification thresholds, tracking
rules, assist visibility or deployment configuration.

## Validation

Eighteen focused tests pass, covering nearby times, wrong team/kind/outcome,
both duplicate orders, identical duplicates, same-time disambiguation, known
and partial-legacy controls, integer/float times, absent artifacts, invalid times,
invalid outcome types, nonmutation, source/target uniqueness, rejected and
contradictory roster mappings, omitted legacy team metadata and fresh-process
package/script imports.
Combined ML/worker validation passes **559 tests** with network denied, plus
**seven** rescan-safety tests in their required import-isolated run. The combined
log is `/tmp/aim-model-suite-evidence-review.log`; the focused log is
`/tmp/aim-shot-evidence-review-after.log`.

Independent review of the initial change found source-only uniqueness,
package-import failure, and omitted/contradictory legacy roster-team metadata.
Five additional tests reproduced **seven failing subtests and one error**
before correction. Initial source copies are preserved under
`/tmp/aim-shot-evidence-review-before/`; the reproduction log is
`/tmp/aim-shot-evidence-review-before.log`. The matcher now receives both
cohorts, `insights` supports package and direct-script imports, and roster
mapping uses unique validated target-team evidence. All 18 tests now pass.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools \
  ml/.venv/bin/python -m unittest \
  ml.tools.test_shot_evidence_matching \
  ml.tools.test_player_stat_availability \
  ml.tools.test_player_identity_integrity \
  ml.tools.test_insight_point_availability \
  ml.tools.test_insights -v
```

The cache-only comparison against `177c337` preserves every loaded insight shot,
roster-minutes mapping and attributed player-stat record for both development
games: 120 Mitty and 142 Riordan attribution records. All 20 input checks per
game retain their hashes (39 distinct paths; the games config is shared). No
artifact was regenerated. Exact differences and hashes:
`/tmp/aim-shot-evidence-cache-replay.json`. Repeating this comparison after the
review fixes again preserves all outputs and hashes; the final evidence is
`/tmp/aim-shot-evidence-reviewed-cache-replay.json`.

## Limits

Exact matching deliberately abstains if independently generated artifacts shift
their shot times. No tolerance is invented. Context checks cannot certify film,
checkpoint, source-frame or run identity: a wrong-film artifact with the same
timestamp and matching context still needs artifact provenance to reject it.
Partial legacy metadata provides less protection. Nor does a compatible record
establish that its predicted value, identity or outcome is physically correct.
These synthetic integrity controls and unchanged development-cache outputs are
not a basketball-accuracy measurement, new-game validation or a gain in coach
time. No footage decoding, detector inference, training, installs, live data or
required coach review is involved.
