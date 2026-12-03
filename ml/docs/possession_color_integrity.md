# Possession holder-color integrity

## Scope and inspected contract

This change is limited to `worker/possession_events.py` and its new synthetic
regressions. `ml/tools/possession.py`, shot scoring, point geometry and team
thresholds are unchanged. Existing holder-reader fixes, worker fallback tests,
rebound evidence documentation and adapter-integrity documentation were inspected
before changing the boundary.

`read_holder_colors(doc, runs, video)` mutates the supplied hold dictionaries and
returns no coverage/result object. For each successful torso crop, it writes
`lab`, `dark`, `stripes` and a nonempty `pix` sample. `floor` is optional: a valid
torso need not have a usable below-feet crop. Failed target reads and empty torso
crops silently skip that hold; seek/grab/processing failures can raise after
earlier holds have already been modified. A normal return does not establish
complete extraction.

`run_v2(doc, split, window, half_break, groups, hruns)` returns `(timeline, events)`.
It computes pixel votes, labels holders, aggregates votes over track IDs, builds
the possession timeline and emits rebounds, turnovers, steals and assists.
Assists also use newly extracted short holds with track-voted teams. Events do
not carry a complete set of contributing hold IDs or a direct/indirect film
provenance flag. Rebound reasons such as `no_control_seen`, `inferred_repeat_shot`
and `corroborated_track_team` explicitly distinguish different evidence paths.

## Reproduced failures

The final eight-test regression module produces **14 failing subtest checks and
zero errors** against the pre-patch worker, loaded from Git HEAD into an isolated
in-memory module. The same final module passes with the patched worker.

- The real holder reader, with a mocked capture returning generated arrays,
  successfully samples the first hold and then either fails a target read or
  skips an offscreen torso. Previously `any("pix" in run ...)` set the global
  `film_read` flag true and removed the confidence reduction from every event.
- Empty, incomplete, malformed, non-finite or out-of-domain synthetic color
  payloads were accepted merely because the `pix` key existed. Ten invalid
  payload cases reproduce false success. These are collaborator-boundary
  fixtures, not evidence that the current reader emits each malformed value.
- A synthetic reader writing `lab`, `dark` and `stripes` but no pixels left
  `film_read` false while those fields still reached the real `run_v2` rules.
  Its stripe/referee handling removed the two synthetic baseline events even
  though metadata claimed tracker fallback. A partial valid-payload fixture also
  failed equality with the clean tracker-only result. These two tests exercise
  real deterministic possession rules, not stubbed event generation.

Already-correct controls remain covered: a genuine no-op on fresh holds, empty
holds, no video, exception after one complete sample, complete valid payloads,
optional floor sampling, hidden steals/assists and safe exception diagnostics.

## Bounded fix

Color extraction now uses the existing exception fallback policy for any
incomplete or invalid pass as well:

1. A successful pass requires at least one hold and valid reader output for
   **every** requested hold. The validator checks nonempty lists of Lab triples,
   finite channels in the reader's 0–255 domain, dark fraction in 0–1, finite
   nonnegative stripe count and optional valid floor Lab. These are structural
   and representation-domain checks, not new basketball/team thresholds.
2. If any hold fails validation, all five raw color fields are removed from
   **all** holds before `run_v2`. The same cleanup runs for exceptions and other
   no-film paths. No partially successful torso/floor/referee evidence survives
   a claimed tracker-only fallback.
3. Fallback emits `film_read: false`, a fixed diagnostic, and the existing
   `NO_FILM_FACTOR = 0.7` for both confidence and `parts.event`. For example,
   turnover/steal/assist confidences remain 0.42/0.35/0.28 on fallback versus
   0.6/0.5/0.4 on a complete pass. Both hidden event types remain hidden.

This deliberately discards good samples alongside bad or missing samples. It
extends the established all-or-nothing exception path rather than introducing a
mixed-evidence policy, a new confidence multiplier or timestamp/track heuristics.
Successful complete payloads retain their colors and existing confidence lookup.

## Exact limitations and unresolved semantics

- **One successful read does not imply every event has film evidence.** Even a
  complete pass only establishes that all requested sustained holds had valid
  extraction payloads. It does not prove usable jersey votes, correct teams,
  possession accuracy, source-frame alignment or directly observed events.
- `info.film_read` and the copied `detail.film_read` remain batch-level extraction
  status, not event-level evidence assertions. Fully read batches can still emit
  inferred rebounds or events whose teams depend on track aggregation. Existing
  rebound `detail.evidence` is preserved; it is not overridden by this flag.
- Retaining mixed colors and safely deciding each event's confidence would need
  explicit dependency/provenance propagation through track voting, timeline
  smoothing and event generation. That is a semantic redesign outside the owned
  worker boundary. No mapping from nearest event time, event track ID or local
  sample presence is invented here, and no production provenance fix is claimed.
- Validation cannot detect plausible but wrong pixels, wrong-film/source binding,
  codec/PTS alignment errors or actual basketball accuracy. Invalid/no-op fixture
  behavior is not a measured incidence rate on real films.
- Persisted caches and historical events are not regenerated or repaired. No
  claim is made about changes in real-game totals or extraction coverage rates.

## Verification

```sh
ml/.venv/bin/python -m unittest \
  worker.test_possession_color_integrity worker.test_possession_events \
  ml.tools.test_holder_video_reader ml.tools.test_rebounds \
  ml.tools.test_assists ml.tools.test_assist_identity -q
git diff --check
```

Result: **103 tests pass**; whitespace validation passes. Capture tests mock
OpenCV I/O and supply tiny generated NumPy images; no video is opened or decoded.
The real-rule regressions use generated track documents. No model inference,
real-film decoding, training, installs, network, live operations, commits,
pushes or subdelegates are used. Parent-owned files and shared edits are not
modified.

## Parent verification and cached controls

The parent independently loaded the pre-change worker from `1d6a3fd` and reran
the final eight-test regression module: 14 failing checks, zero errors. The
patched focused suite passes all 103 tests. Broad worker/ML verification passes
451 tests with socket connections forbidden; the existing seven rescan-safety
tests pass separately because their module-import isolation assertion conflicts
with combined discovery. Concurrent artifact-audit tests are outside this count.

Both development-game holder caches have complete structurally valid payloads:
Mitty 1,322/1,322 holds; Riordan 1,622/1,622 holds. A cache-only replay supplies
independent copies of the same raw holder identities/colors to both worker
versions, retains the real short-hold extraction path for hidden assists, and
uses Valley light-blue/opponent white team mapping. All 106 Mitty and 124
Riordan event objects match exactly, including confidence and hidden flags.
Both versions report `film_read: true`; all eight input file hashes are unchanged.

This replay forbids socket connections and film capture. It uses previously
extracted colors, not fresh video extraction, and establishes neither general
extraction completeness nor basketball accuracy. Partial real-film passes may
lose useful samples under the deliberate all-or-nothing fallback policy.

Canonical artifacts: `/tmp/aim-possession-color-replay.py` and
`/tmp/aim-possession-color-replay.json`; baseline failures:
`/tmp/aim-possession-color-before.log`. The initial harness/report are preserved
under `.initial.py`/`.initial.json`: they patched short holds too and used a fixed
group mapping. Their event counts are excluded from the canonical comparison.

```sh
PYTHONPATH=. ml/.venv/bin/python /tmp/aim-possession-color-replay.py
```
