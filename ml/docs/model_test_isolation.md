# Model test import isolation

## Test-order regression

The rescan safety test checked that `makes_eval` was absent from the parent
interpreter's entire `sys.modules`. Running make-evaluation tests first imports
that module legitimately, causing the unrelated safety assertion to fail. This
forced previous combined verification commands to exclude seven safety tests
and run them separately.

The ordered run of `ml.tools.test_makes` followed by
`ml.tools.test_rim_rescan_safety` reproduced one failure in 33 tests before the
change. It now passes all 33 tests without removing modules from the parent or
skipping safety assertions.

The safety import check runs in a fresh isolated Python interpreter. A meta-path
guard rejects importing `makes_eval`, and the probe denies socket connections,
DNS helpers, and subprocess launches during import. The parent waits at most
30 seconds and reports the child stderr if verification fails. Existing artifact
no-clobber and hash-integrity checks remain in the same test.

This checks the safety module's import boundary, not what unrelated earlier
tests imported. It is not a complete information-flow or file-access audit.
No production model, threshold, stat calculation, or experiment was changed.

## Complete verification

On December 10, 2026, **624 ML/worker tests pass in one discovery run**, with
no safety-test exclusion or separate safety invocation:

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools \
  OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 ml/.venv/bin/python - <<'PY'
from pathlib import Path
import unittest
loader = unittest.TestLoader()
suite = loader.discover("ml/tools", pattern="test_*.py")
for path in sorted(Path("worker").glob("test_*.py")):
    suite.addTests(loader.loadTestsFromName("worker." + path.stem))
raise SystemExit(not unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful())
PY
```

The run uses synthetic fixtures plus existing read-only local artifact-integrity
checks. No new inference, actual-film decoding, training, installations, source
artifact writes, live operations, or deployments occur. Passing tests do not
establish basketball accuracy or deployed compatibility.
