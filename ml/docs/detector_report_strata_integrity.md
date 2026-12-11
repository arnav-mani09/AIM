# Annotation-defined rim subgroup reporting

## Reproduction

`detector_report.py` divides rim recall into main/ceiling groups using a relative
height threshold derived from annotation boxes. Before this fix, its matched
objects were prediction boxes, while its missed objects were annotation boxes.
A matched prediction could cross the subgroup boundary even though its target
annotation did not, changing both subgroup denominators and reported recall.

A synthetic CLI fixture has three rim annotations: one above the threshold and
two below it. Its sole matched prediction overlaps the upper target at IoU about
0.67 but extends across the height threshold. Against `f76d7f5`, the existing CLI
reported three main labels and zero ceiling labels. The annotation-defined
counts are two main labels and one ceiling label. This regression fails against
the previous actual report implementation, not a missing new helper.

## Bounded fix

The existing greedy matcher now optionally returns matched annotation objects
instead of matched prediction objects. Only the rim-subgroup calculation opts
in. Default callers, overall class precision/recall, confidence-cutoff selection,
score order, IoU threshold, assignment decisions, misses, wrong predictions, and
mistake-overlay boxes remain unchanged. No second matching algorithm was added.

The synthetic report now gives main recall `0/2` and ceiling recall `1/1`, while
retaining overall rim recall `1/3` and precision `1`. These are fixture values,
not measurements of the AIM model or actual games.

## Verification and limits

Five new test methods cover the actual CLI, default prediction identity,
matched-target identity, duplicate proposal handling, unmatched outcomes, and
cutoff/category controls. The report, frozen-baseline contract, and resolution
evaluation suites pass **23 tests** under network denial:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools ml/.venv/bin/python \
  -m unittest ml.tools.test_detector_report_integrity \
  ml.tools.test_local_detector_baseline ml.tools.test_detector_resolution_eval -q
```

All report files in the regression are temporary synthetic fixtures; image reads
and image writes are mocked. No existing reports, cached predictions, labels,
checkpoints, or frozen evidence were regenerated or rewritten. There was no
inference, real-film decoding, training, installation, or deployment.

The relative-height main/ceiling heuristic itself remains unvalidated and
unchanged. The fix does not establish correct basketball hoop identity,
annotation completeness, prediction provenance, holdout independence, or new
model accuracy. Historical subgroup reports require explicit recomputation from
their original bound inputs before any corrected numerical claim.

The subsequent combined ML/worker discovery passes **617 tests** with the
previously documented import-isolated safety suite run separately.
