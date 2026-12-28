# Player color boundary and capture integrity

## Coordinate-space follow-up (December 10, 2026)

`ColorCheck` previously cropped native decoded film directly with detector-space
boxes. Those spaces differ for a higher-resolution original or smaller playback
copy. A deterministic two-times-larger synthetic frame returned the opposite
color group; a half-size frame incorrectly made a visible torso unavailable.
Neither reproduction used actual film or human identity labels.

The color check now validates the tracks' positive integer `[width, height]`
before capture acquisition and resizes decoded frames into that coordinate
space with `INTER_LINEAR`, as the possession color reader already does.
Matching-size frames retain the exact original pixels and skip resizing. Crop
clamping, classification thresholds, attribution ordering, nullable scoring,
track ownership checks, and capture lifetime safeguards remain unchanged.

Four new test methods reproduce 11 failing checks before this change; the color,
identity, and player-value suites pass **41 tests** afterward under network
denial. The fixture's coordinate-space metadata is now explicit.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools ml/.venv/bin/python \
  -m unittest ml.tools.test_player_color_integrity \
  ml.tools.test_player_identity_integrity ml.tools.test_player_stat_availability -q
```

This fixes spatial sampling, not source-film identity, temporal alignment,
color calibration, or real-player attribution accuracy. No inference, real-film
decoding, new labels, or refreshed game artifacts were produced. The separate
legacy diagnostic crop-sheet function is outside this classifier fix.

## Scope

Bounded synthetic audit against HEAD `e10adb7`, restricted to
`ml/tools/player_stats.py`, the new `ml/tools/test_player_color_integrity.py`,
and this document. No basketball accuracy claim is made.

## Reproduced before changing production code

The final 12-test regression module ran against the unchanged implementation:
**10 failing checks, zero errors** (subtests count separately).

- Three wholly out-of-frame boxes on a 20-by-20 black BGR array,
  `(-20, 0, -4, 20)`, `(0, -20, 20, -4)` and `(-20, -20, -4, -4)`,
  incorrectly returned group `0`, rather than `None`. With Lab centers
  `[0, 128, 128]` and `[255, 128, 128]`, unrelated visible pixels gave a
  confident color match. For the first box, the horizontal torso slice was
  `0:-8`, which NumPy interprets as the first 12 image columns, not an empty
  off-frame region. The other boxes demonstrate the same vertical defect.
- Six capture-lifetime checks observed zero `release()` calls: successful
  attribution, an empty shot list, a skipped-only shot list, a shooter
  exception, a capture-read exception and a color-conversion exception.
  Exceptions remained observable, but explicit cleanup was absent. This
  establishes missing deterministic release, not a measured native handle leak
  rate or a claim about OpenCV finalization timing.
- Malformed centers `[[0]]` raised the existing `IndexError` after capture
  acquisition, with zero releases: one additional constructor-lifetime failure.

The initial 11-test draft produced nine failures. Read and conversion exceptions
were then separated so both cleanup failures were independently demonstrated
before any production edit; the final baseline above is the canonical count.

## Minimal changes

- Clip both endpoints of both torso axes into the image dimensions. Preserve
  the original integer conversion, 15–50% vertical torso selection and central
  half-width geometry. Empty crops still return `None`; no new fallback is added.
- Build the existing center arrays before acquiring the capture. Malformed
  centers still raise their original exception, now without acquiring a resource.
- Wrap the unchanged attribution loop in `try/finally`, releasing its capture
  on success, empty/skipped input and exceptions. The no-video path acquires
  and releases nothing. Exceptions are not translated into fallback results.

No changes are made to `ShotEvidenceIndex` matching, nullable point arithmetic,
ownership rejection, team/identity rules, or confidence/color thresholds.
Valid in-frame and partially clipped crops are checked pixel-for-pixel against
the old slicing behavior. Black/white controls still identify groups `0`/`1`;
the ambiguous gray control still abstains. A complete valid attribution record,
including a zero-valued box timestamp and confidence `0.85`, is unchanged.

## Verification results

Focused command:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools \
  ml/.venv/bin/python -B -m unittest ml.tools.test_player_color_integrity -q
```

After the fix: **12 tests pass**. Tests deny `socket.socket`,
`socket.create_connection` and `socket.getaddrinfo` during imports and execution.
Every capture is mocked; images are tiny generated NumPy arrays. OpenCV performs
only CPU color conversion, never real-film opening or decoding. Attribution
inputs are mocked in memory without fixture files.

Focused compatibility run: **54 tests pass** across:

- `ml.tools.test_player_color_integrity`
- `ml.tools.test_player_identity_integrity`
- `ml.tools.test_player_stat_availability`
- `ml.tools.test_shot_evidence_matching`

The compatibility runner used an inline, non-persisted Python harness with
network and real-capture denial. It replaced `TemporaryDirectory` with unique
logical paths and redirected fixture/output `Path.write_text`, `Path.read_text`
and `Path.exists` operations to a Python dictionary (356 logical paths).
Thus existing compatibility tests, including the CLI serialization test, wrote
no fixture or output files. The subprocess-only
`test_clean_package_import_and_direct_script_execution` was excluded because
its child processes would not inherit these in-process guards. No other tests
were excluded. `git diff --check` passes.

No inference, real film, network, installs, data/artifact writes, training,
deployments, commits or subdelegates were used. Only the three owned source,
test and documentation files were written. Existing caches and production
artifacts were not read or regenerated. Synthetic checks establish boundary
and deterministic resource-lifetime correctness, not film coverage, team
accuracy, player accuracy or improved basketball statistics.

## Parent verification

Independent execution of all 12 tests against `e10adb7` reproduced the same
**10 failing checks, zero errors**. Log:
`/tmp/aim-player-color-parent-before.log`. The normal 55-test compatibility run,
including the fresh-process package/script smoke test, passes with OS-level
network denial. Unlike the agent's in-memory-only runner, this run allows the
other suites' synthetic temporary files; it does not access real footage.

The full combined ML/worker run passes **571 tests**, with the existing seven
rescan-safety tests run separately for their import-isolation requirement.
Combined log: `/tmp/aim-model-suite-player-color.log`. No real-film accuracy or
output-parity evaluation is implied by these synthetic regressions.

## December 28: finite references and degenerate ties

The offline `ColorCheck` accepted non-finite color references and selected group
1 when comparisons against NaN could not establish either group as nearer. It
also selected group 1 when the observed torso exactly matched two identical
references: both distances were zero, so the previous ratio test did not mark
the evidence ambiguous. These are synthetic numerical correctness failures,
not evidence that current game caches contain those references.

References now require two three-channel, finite Lab vectors in `[0, 255]`
before acquiring a video capture. Malformed shape/type/range errors raise
`ValueError` rather than leaking into distance comparisons or relying on an
incidental indexing/unpacking exception. Exact equal distances abstain,
including the zero/zero case. The existing 1.2 distance-ratio threshold remains
unchanged, as do valid clear-color, uncertain-color, crop, clock and cleanup
controls. An abstention does not manufacture a replacement player identity.

Three added test methods cover degenerate ties, malformed/non-finite reference
vectors and ordering controls. The existing malformed-reference lifetime test
now expects the explicit validation error. Against the parent source the
expanded 19-method suite has 11 failures and four errors; these arise from
synthetic reference fixtures and the strengthened error contract, not missing
dependencies. No real video capture is opened by the tests.

The final pipeline passes all 892 ML/worker tests with OS network denial.
The backend/frontend source is unchanged from the preceding full passing
checkpoint (741 backend tests, frontend reliability and TypeScript). No current
game cache or film was regenerated for this reference-validation follow-up.
