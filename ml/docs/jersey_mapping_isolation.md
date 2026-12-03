# Call-local shot jersey mapping

## Risk and pre-change reproduction

`worker/shot_events.py::build_events` formerly saved
`shot_split.jersey_groups`, installed a lambda returning that call's coach-color
mapping, called `split`, and restored the saved function in `finally`. The
restoration handles serial exceptions, but does not isolate overlapping calls
sharing the same imported module. It is not a thread-local binding.

Before changing either production file, the new CPU-only test
`worker/test_jersey_mapping_isolation.py` deterministically reproduced both
cross-call labeling and a leaked global lambda. It uses real `build_events`,
real color matching, and real `split`, including shooter selection, motion,
halftime/window filtering, basket voting, event validation, and box scoring.
Only game-window discovery and shot-attempt discovery are replaced with fixed
synthetic evidence. No film or inference is involved. The two independent
synthetic documents have the same tracks but opposite coach-color mappings.

The schedule uses `threading.Event`, bounded waits, and two executor workers,
not sleeps or probabilistic load:

1. A enters the split wrapper after installing mapping A and waits.
2. B enters after installing mapping B, completes the real split, and waits
   inside the wrapper, before its `build_events` restoration.
3. A completes the real split while B's lambda is still installed, then
   finishes its `build_events` and restores the original helper.
4. B returns from the wrapper and restores what it saved: A's lambda.

Pre-change observed output:

```text
A serial event teams:  ['valley', 'opponent']
A overlap event teams: ['opponent', 'valley']
A serial votes:  {'valley_left_first': 0, 'valley_right_first': 2}
A overlap votes: {'valley_left_first': 2, 'valley_right_first': 0}
B serial and overlap teams: ['opponent', 'valley']
jersey_groups identity restored: False
```

The initial test failed on full worker-output equality; the separate diagnostic
probe also checked helper identity before test cleanup. The initial failure
log is `/tmp/aim-jersey-mapping-before.log`. Test cleanup restores the original
helper even when the pre-change implementation fails, preventing contamination
of other tests. Synthetic shot times also exercise an out-of-window attempt on
each side, a halftime warmup, and fractional event-time rounding.

## Fix and compatibility

`shot_split.split(doc, shots, game, window, half_break=None, names=None)` now
accepts a call-local tracker-group-to-team mapping. `names is None` invokes
the existing `jersey_groups(doc, game)` path, preserving both omitted-argument
and explicit-`None` behavior. Existing four- and five-positional-argument
callers remain valid, including the CLI. An explicit mapping is copied within
the splitter; even an empty mapping is honored rather than invoking fallback.

The worker passes its existing `group_names` result as `names=names`, and
continues passing that same local mapping to possession extraction. It no
longer assigns to or restores a module-global helper. Successful and failing
overlapping worker calls cannot exchange their jersey mappings through this
mechanism. This is not a blanket thread-safety guarantee for all model code,
nor permission to share mutable shot dictionaries between calls: the splitter
still annotates its supplied shot objects as before.

No team-voting thresholds, warmup/dead-ball/FT/foul rules, geometry handling,
integrity checks, evidence-window behavior, confidence rules, or point
classification were changed.

### Caller and mock audit

- `worker/shot_events.py`: migrated to the explicit mapping.
- `ml/tools/shot_split.py::main`: unchanged; the existing game-config fallback
  remains the default. The CLI itself was not run because it writes caches.
- `ml/tools/makes_eval.py::run_pipeline`: the parent migrated this remaining
  override to the same explicit mapping argument. A real-split regression
  reproduced global mutation during both successful and failing evaluator
  calls before the migration; both now keep the helper unchanged throughout.
- Existing splitter mocks in `worker/test_shot_events.py`,
  `worker/test_possession_events.py`, and
  `ml/tools/test_point_geometry_integrity.py` use mock return values or a
  raised exception, not fixed-signature adapters or exact old call-argument
  assertions. They accept the additional keyword unchanged. Repository-wide
  searches found no other direct Python callers/aliases requiring migration.
- Direct users of `jersey_groups`, such as possession and player-stat tools,
  retain the unchanged helper. No out-of-ownership integration-test changes
  were necessary. Parent-owned `worker/film_worker.py`, artifact-integrity
  tests, and artifact documentation were not edited.

## Validation

The six new tests cover deterministic successful overlap, overlap with a real
split failure injected through motion evidence, subsequent-call isolation,
helper identity while calls are active and after completion, full serial
worker-output equality, default and explicit-`None` fallback, explicit and
positional mappings, empty mapping semantics, mapping non-mutation, legacy
calls without halftime, and forwarding the same call-local mapping to
possession for both color directions and guessed colors.

```sh
PYTHONPATH=ml/tools:worker ml/.venv/bin/python -m unittest \
  worker.test_jersey_mapping_isolation worker.test_shot_events \
  worker.test_timebase worker.test_possession_events \
  worker.test_possession_color_integrity test_point_geometry_integrity \
  test_evidence_windows test_rebounds test_assists test_assist_identity \
  test_holder_video_reader test_makes -q
git diff --check
```

The related regression suite passes **213 tests**. The two synchronized overlap
tests additionally pass 25 repetitions each, **50 tests**, in one process.
Regression log: `/tmp/aim-jersey-mapping-regressions.log`; repeated-overlap log:
`/tmp/aim-jersey-mapping-repeat.log`.

### Cached serial parity

Before the production edits, `/tmp/aim-jersey-mapping-parity.py` captured full
objects from both available v4 game caches. The same script ran after the fix:

```sh
PYTHONPATH=ml/tools:worker ml/.venv/bin/python \
  /tmp/aim-jersey-mapping-parity.py before
PYTHONPATH=ml/tools:worker ml/.venv/bin/python \
  /tmp/aim-jersey-mapping-parity.py after
```

For cached split replay, the script uses cached attempts, game-config windows,
and cached halftime ranges. To avoid importing the inference-heavy
`track_teams` module through the default helper, it supplies a test-only
`jersey_groups` return value computed with the real worker color matcher. The
post-change explicit mapping result also equals that legacy-path result.
This is not a full CLI run or a new validation of the original CLI color helper.

For worker replay, it runs real `build_events` with real window detection,
real attempt extraction, real split, and track-only possession extraction,
without patching those stages. No video is supplied. Complete worker objects
are identical, including events, confidence parts, geometry fields, votes,
dropped counts, possession diagnostics, coverage, and box scores:

- Mitty: 156 cached split shot objects; 214 worker events.
- Riordan: 165 cached split shot objects; 269 worker events.

All full split objects and summary fields also match exactly. SHA-256 manifests
match for all 113 inputs: 55 Mitty track-family files, 57 Riordan track-family
files, and `ml/games.yaml`. No cached outputs were rewritten. Reports:
`/tmp/aim-jersey-mapping-before.json` and
`/tmp/aim-jersey-mapping-after.json`; logs:
`/tmp/aim-jersey-mapping-parity-before.log` and
`/tmp/aim-jersey-mapping-parity-after.log`. These temporary artifacts are local,
not checked into the repository. The replay comparator normalizes through JSON
before comparing because splitter return tuples deserialize as lists.

## Evidence limits

This demonstrates a concrete structural correctness bug under a forced,
valid overlapping schedule and its removal from the worker mapping path. It
does **not** demonstrate that production worker calls actually overlapped in
one Python process, quantify production incidence, or establish an accuracy
gain against labeled games. Opposite synthetic mappings make contamination
visible; unchanged serial cache outputs show compatibility on two existing
development caches, not independent accuracy evidence or exhaustive parity.
Existing guessed-color behavior and imperfect basket voting remain unchanged.

No network access, installs, film decoding, new inference, GPU work, live
operations, commits, pushes, or subdelegation were used.

## Parent recovery and verification

The delegated run ended with a provider error after leaving its implementation,
tests, documentation, and cached replay artifacts. The parent inspected the
partial work rather than assuming completion. Loading worker source from
`531646a` reproduced both synchronized overlap failures; the logs are
`/tmp/aim-jersey-parent-before.log`. The separate evaluator regression produced
two failures before its corresponding fix (`/tmp/aim-jersey-eval-before.log`).

The parent reran the cached serial comparator: all split and complete worker
objects match, with 113 unchanged input hashes, 214 Mitty events, and 269
Riordan events. This rerun's log is `/tmp/aim-jersey-parent-parity.log`.
The broad worker/ML suite passes 469 tests with socket connections forbidden;
the seven rescan-safety tests pass separately because their existing module
import-isolation assertion conflicts with combined discovery. Broad log:
`/tmp/aim-jersey-parent-final.log`. This verifies model call isolation and
cached compatibility, not production concurrency incidence or accuracy.
