# Three-point evaluation: abstentions are not correct twos

## Demonstrated defect

On December 26, 2026, a synthetic field goal with `points: null` and a hand label
of two produced `hand labels: 1/1 right` and returned `(1, 0)` from
`three_point_eval.report`. The classifier legitimately emits null when it cannot
resolve the value. The evaluator's previous non-three-to-two conversion inflated
accuracy instead of preserving that abstention.

## Corrected reporting

- Only predictions equal to two or three enter resolved prediction accuracy.
- All field goals contribute to overall value coverage, including unlabeled ones.
- Hand-labeled shots report both all-label correct counts and resolved-only
  accuracy, with explicit denominators and unknown counts.
- Unknown predictions have separate diagnostic lines, never correct-two credit.
- Team three-point totals remain resolved-three totals and now show unknown FG
  counts alongside them. These are not certified complete totals.
- The two-element return remains `(correct, not_correct)` over labeled shots;
  `not_correct` includes abstentions. It is not a resolved-only confusion matrix.
- Uncertain or absent truth labels remain excluded from accuracy.

Historical accuracy claims produced by the old evaluator must not be treated as
validated resolved-value accuracy without re-evaluation. No historical cache,
label, classifier heuristic or checkpoint was modified or re-evaluated here.

## Verification and limitations

Seven synthetic test methods produced twelve failing checks before the fix.
The corrected methods cover unknowns against both labels, valid correct/wrong
controls, mixed denominators, unavailable truth, unsupported values and empty
input. Run with the existing network-denied integration runner:

```sh
python3 tools/check_coach_demo.py --suite pipeline
```

The pipeline passes 873 ML/worker tests. No film decoding, inference, tuning,
new labels or real-game accuracy measurement occurred. Correct reporting does
not itself improve basketball classification accuracy.

## Made-event evaluator follow-up

The separate `makes_eval.box` also converted every unresolved made FG to two
points. A synthetic single unknown make returned `PTS: 2` and `3PM: 0` despite
having no resolved value. Five new test methods reproduced two failures and two
missing-field errors before the fix; a sixth covers the actual CLI output.

Exact `PTS` and `3PM` are now null when made FG values are unresolved. Additive
`PTS_known`, `3PM_known`, `FGA_unknown` and `FGM_unknown` fields preserve available
information without pretending it is complete. An unknown miss alone does not
hide an otherwise known scoring total. Known FG/FT counts and fully resolved
totals remain unchanged. `event_report` includes this availability-aware
`box_score`; event matching and precision/recall do not depend on shot value.

Both film-enabled and no-film CLI paths show unknown counts and known subtotals.
Unavailable exact totals never produce a numerical difference against Hudl.
No-film mode continues to explicitly suppress value totals. Reports remain
development diagnostics, not independent full-game accuracy certification.

## December 28: game-scoped comparison totals

The three-point evaluator previously searched from a game-ID substring through
the rest of the box-score file. Missing opponent totals could therefore silently
come from the next game; a prefix ID could select a different matchup. Four
synthetic regressions reproduced three assertion failures and one unstructured
missing-game error before the fix. The parser now requires the exact game block
and both teams' three-point totals within it, raising `ValueError` otherwise.
Exact-game controls preserve valid counts. No real labels, films or score files
were modified, and no new accuracy measurement was made.
