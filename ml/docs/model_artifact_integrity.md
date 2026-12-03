# Model artifact publication integrity

## Scope and prior work

This audit covers `worker/film_worker.py` detection/event publication and local
temporary-file reuse. It first inspected the existing source-binding,
detector-output, timebase, and stat-adapter fixes and their tests; those rules
are not duplicated or changed here. See `event_source_binding.md`,
`detector_output_integrity.md`, `model_timebase_fixes.md`, and
`stat_adapter_integrity.md`.

The new tests compile only the actual `_detect_players` and `_make_events`
function bodies from the worker AST. Modal is never imported or initialized.
Storage, probing, detection, and event building are synthetic doubles. Local
film placeholders contain storage-key bytes, not video. This is software-boundary
testing, not inference or evidence of model accuracy or a real-film failure.

## Demonstrated publication bug

`_detect_players` uploaded the serialized detector document to its deterministic
tracks key **before** deriving the returned frame count, track count, and group
summary. If the detector returned an incomplete document, the worker could
replace a previously valid tracks object and then raise `KeyError` while
building the response. A failed call therefore did not imply the referenced
artifact remained untouched.

The initial 10-test suite, run before changing production, had three failing
subtests: detector documents missing `frames`, `tracks`, or a track's `group`
all uploaded before raising. The storage double writes actual gzip bytes to
an in-memory key/object map, initially seeded with valid tracks. These are
injected incomplete collaborator returns; this audit did not demonstrate that
the current detector produces them on a real film.

The fix moves construction of the existing summary before serialization and
upload. The same required field accesses now fail before publication; valid
documents and response fields remain unchanged. There is no new schema,
completeness heuristic, threshold, model setting, or checkpoint change. Valid
observations with no tracked players remain publishable. Nothing is filtered
or repaired.

## Other audited behavior and compatibility controls

- Detection download/probe failures, raised inference errors, and JSON
  serialization errors do not upload tracks. Upload errors propagate rather
  than returning success.
- Each detection call already creates a fresh `TemporaryDirectory`. A failed
  call's local source is removed. A subsequent call for another source
  downloads into a different directory; the synthetic detector reads that
  current source's bytes, not the failed call's bytes.
- Event tracks decompression/parsing and event-builder exceptions happen
  before event publication. A raised builder error leaves an existing stored
  event object unchanged. A retry downloads its requested film to a different
  temporary directory and passes only that current file to the builder.
- A partial film download is not passed to the builder. Existing no-film
  behavior remains: extraction can return validated shots and explicitly
  unavailable possession coverage. Optional unavailability is not itself a
  failed entire analysis, and this change does not suppress valid shots.
- Event serialization/upload failures propagate. Existing coverage fields and
  `hidden` flags on assists and steals are preserved, not promoted to visible
  stats. Their extraction/visibility rules are unchanged.
- Explicit source keys remain authoritative and skip discovery, including
  when their basename differs from the tracks key. Failed explicit downloads
  do not discover a replacement film. Exact-stem discovery, original/proxy
  preference, pagination, ambiguity abstention, and legacy output-key behavior
  remain covered by the unchanged `worker.test_film_source` suite.

## Offline validation

Focused standard-library-only command:

```sh
python3 -m unittest worker.test_model_artifact_integrity worker.test_film_source -v
```

The final artifact suite has 11 tests; with the 20 source-binding tests this
command passes 31 tests. The broader existing synthetic suites also pass:

```sh
ml/.venv/bin/python -m unittest worker.test_model_artifact_integrity \
  worker.test_film_source worker.test_vision worker.test_timebase \
  worker.test_shot_events worker.test_possession_events -q
```

The broader run passed **97 tests**, with socket connection entry points
patched to raise. Detector/timebase tests use synthetic CPU tensors and mocked
model loading, not checkpoint inference. No real film decoding, training,
network, installation, live-state access, deployment, commit, or push was
performed. Parent-owned possession edits and holder-color tests/docs were not
modified.

## Bounds

Parent verification independently loaded the pre-change `_detect_players` and
`_make_events` bodies from `f373c8f`: all three missing-field publication
regressions fail before this fix. The focused 97-test suite passes afterward.
The broad worker/ML suite passes 462 tests with socket connections forbidden;
the existing seven rescan-safety tests pass separately because their module
import-isolation assertion conflicts with combined discovery. Logs:
`/tmp/aim-model-artifact-before.log` and `/tmp/aim-model-artifact-final.log`.

This is an ordering fix, not a comprehensive detector-document validator. The
existing detector and stat adapters retain their own checks. A prior successful
remote artifact is intentionally not deleted on failure. The worker does not
read an old local output as a retry fallback.

Tests do not establish remote storage atomicity, behavior after a remote write
commits but its acknowledgement fails, or concurrent-job ordering at stable
keys. They do not certify arbitrary explicit film/track identity, native video
timestamps, decoding completeness, or an inference-quality gain. No historical
artifact is rewritten, and no new provenance claim or artifact-key redesign is
introduced.
