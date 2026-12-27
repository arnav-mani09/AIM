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
