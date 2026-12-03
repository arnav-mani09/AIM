# Stat adapter integrity

## Scope and evidence

Audited `worker/shot_events.py` at baseline commit
`8bd0734bddf5bb9654fb62f1a274c8b20b91fd20`, including its tracks input,
game-window/split handoff, optional classification, possession handoff, and
conversion to persisted event fields and box scores.

The six `AdapterIntegrityTest` methods reproduce **23 failing test/subtest
checks, with no test errors**, when run against the baseline adapter. These
are synthetic collaborator-boundary fixtures, not evidence that a particular
real film produced malformed extractor output. The failures are observable
adapter behavior: accepting such output changes totals or publishes invalid
rows. No production film, new inference, model evaluation, or current-game
statistics were used.

## Demonstrated failures and fixes

- A shot with `made="false"` became a made basket through `bool(...)`;
  integer outcomes were also silently accepted. Outcomes now retain their
  original type and must be booleans before a result can be returned.
- Duplicate shots counted points twice; duplicate rebound rows counted two
  rebounds. Repeated `(type, persisted timestamp, team)` identities now fail
  extraction. This is an exact persisted-call identity check, not a
  time-distance heuristic or fuzzy deduplication. Conflicting calls at the
  same identity are rejected rather than choosing one.
- NaN, negative, and out-of-window event times, unknown teams, non-finite
  confidence/court coordinates, malformed shooting calls, and invalid shot
  evidence scores could escape the worker. A field goal with `points=4`
  silently became a two. The adapter now rejects these boundary violations.
  Raw shot times are checked before conversion; persisted times retain the
  existing two-decimal rounding, including rounded span endpoints.
- Possession rows were appended before checking `info.error`. Error results
  could therefore still publish rows even while their category coverage said
  unavailable. Invalid optional rows also contaminated the shot result or
  made a later consumer reject the entire payload. Possession output is now
  validated and copied before appending. Explicit extraction errors publish
  no possession rows. Malformed/duplicate optional results discard the entire
  optional batch, retain validated shots, and report unavailable play coverage
  with an exception-class-only diagnostic. They are not relabeled as
  successful zero rebounds or turnovers.
- The outer adapter accepted visible `ast`/`stl` rows from its collaborator.
  The normal possession converter already hides them; the outer handoff now
  also forces hidden flags on copied rows without mutating the producer's
  dictionaries. Assists and steals remain unavailable as visible stats.

Invalid required shot output raises rather than silently omitting attempts or
returning a misleading partial points total. This worker change does not itself
alter persistence transactions or promise retention behavior in external
callers. Optional possession validation is deliberately atomic: a malformed
batch is unavailable, not a partially recovered extraction.

## Preserved behavior and audit findings

- Missing/empty tracks already fail rather than returning successful zero
  stats. Tests exercise this existing fail-closed behavior; no new tracks
  schema, timestamp repair, frame reordering, or tool-rule changes were added.
- A real split over synthetic track observations still filters attempts
  outside the game span and halftime, rounds retained shot times, and assigns
  the correct opposite teams across halves. The temporary jersey-group
  adapter is restored on success and on split exceptions.
- A real track-only extraction with no shots still succeeds: shooting totals
  are zero, successful empty rebounds are zero, and the synthetic turnover is
  retained. Empty successful extraction is distinct from skipped/failed
  extraction. Tracker-only team fallback remains a successful extraction,
  with the existing lower confidence.
- Per-category `partial`/`unavailable`/`complete` box-score semantics remain
  unchanged and independently covered for rebounds and turnovers. No assist
  totals or visible-assist feature is enabled.
- Existing copied-dictionary three-point classification and rollback tests
  still pass. Partial classifier failure does not leak geometry or changed
  shooter identities; successful classification retains those updates.
  Existing free-throw/field-goal scoring and hidden/deleted-row exclusion tests
  also remain intact.
- No shot/make/rebound thresholds, model weights, team-vote rules, or
  basketball classification rules were tuned. This is adapter correctness,
  **not a measured improvement in model accuracy**. The input document is
  still interpreted by the underlying rules; this audit does not certify all
  malformed track structures or concurrent use of the temporary global
  jersey-group override.

## Offline validation

```sh
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python -m unittest \
  worker.test_shot_events worker.test_possession_events -q
```

Result: **38 tests pass**, using the existing CPU environment. Film-dependent
tests mock their readers/captures, including the unreadable-film fallback;
the end-to-end synthetic track tests pass no video. No film frames were decoded,
and no network, installs, paid/GPU execution, training, or commits were needed.

To replay the six boundary regressions against the baseline without replacing
working-tree files:

```sh
PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python - <<'PY'
import subprocess
import unittest
from worker import test_shot_events

before = subprocess.check_output([
    "git", "show", "8bd0734bddf5bb9654fb62f1a274c8b20b91fd20:worker/shot_events.py"
], text=True)
module = test_shot_events.shot_events
exec(compile(before, module.__file__, "exec"), module.__dict__)
suite = unittest.defaultTestLoader.loadTestsFromTestCase(
    test_shot_events.AdapterIntegrityTest)
result = unittest.TestResult()
suite.run(result)
print(result.testsRun, len(result.failures), len(result.errors))
PY
```

Expected baseline counts: `6 23 0`. This loads the before-source only in the
test process; it does not modify files or create a checkout.
