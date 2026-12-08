# Player identity integrity: conflicting track ownership

## Demonstrated issue

`ml/tools/player_stats.py::player_index` previously assigned each track to the
last player containing it. Two player entries claiming track `7` (including
integer `7` versus string `"7"`) silently overwrote each other. JSON insertion
order therefore decided player attribution without any change to evidence.

Before editing production source, a synthetic CPU-only suite ran nine tests
and reported five failing assertions, including both mapping orders, cross-team
conflict, integration rejection, and rejection/non-mutation. A separate
network-guarded probe ran real `attribute` with fixed shooter evidence and the
same conflicting players in reversed order:

```text
{'player': '23', 'player_key': '0#23', 'step': 'own number', 'confidence': 0.85}
{'player': '12', 'player_key': '0#12', 'step': 'own number', 'confidence': 0.85}
```

The pre-fix test output is `/tmp/aim-player-identity-before.log` on the validation
machine; the regression fixture is self-contained and needs no logs
or real-game assets. No commit was made as part of this work.

## Bounded fix

`player_index` retains its existing string normalization of track IDs, but
raises `ValueError` if a normalized ID belongs to different player keys. The
message identifies the track and both owners. This rejects inconsistent input
before shooter selection, color/video checks, or the attribution fallback chain.
The CLI computes attributions before writing its output, so a rejected mapping
does not write a new player-stat result. Existing output files are not removed
or marked stale by this change.

Failing closed is intentional: choosing either owner or removing just one claim
would invent identity evidence, and merely excluding the track from the index
would still leave both players eligible in the existing on-court fallback.
This fix does not add a nearest-teammate promotion or a replacement heuristic.

Valid one-owner mappings retain their output. Repeated entries within the same
player are idempotent; the same jersey number on different teams is permitted
when track ownership is distinct. Input dictionaries are not mutated. No
thresholds, confidence values, shooter selection, point rules, jersey parsing,
or assist/steal behavior changed.

## Validation

Run from the repository root, using the existing environment:

```sh
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools ml/.venv/bin/python \
  -m unittest -v test_player_identity_integrity
git diff --check -- ml/tools/player_stats.py \
  ml/tools/test_player_identity_integrity.py ml/docs/player_identity_integrity.md
```

The final suite contains 11 passing tests. Network socket creation, connection
helpers, and DNS lookup raise immediately during module import and each test.
These are Python-level guards, not an operating-system network sandbox. Only
stdlib and the already-installed YAML dependency are used. The tests create
temporary synthetic JSON/YAML inputs and exercise real indexing, attribution,
and box scoring. Team/color mapping and shooter evidence are fixed mocks;
`ColorCheck` is forbidden, and no video path is supplied. Final unittest output
is also captured at `/tmp/aim-player-identity-after.log`.

Controls cover valid mixed integer/string IDs, reversed valid mapping order,
empty mappings, duplicate entries within one owner, same jersey across teams,
input non-mutation on success/failure, independent analyses including recovery
after a rejected input, exact valid attribution/box-score preservation, and
unknown attribution preservation. Regressions cover same-team and cross-team
conflicts and rejection through `attribute` instead of confident naming.

## Scope and limitations

- Inspection found `players` and `track_player` are created per `attribute`
  call; this patch addresses no demonstrated cross-analysis mutable-state bug.
- This checks conflicting player keys, not whether a jersey read is true. It
  does not validate number syntax, repair invalid OCR/model reads, reconcile
  duplicate jersey numbers under different keys, or detect identity switches
  within a single track. Those require separate evidence/contracts.
- Existing own-number confidence is not calibrated here. It remains `0.85` for
  valid gather-based attribution; inconsistent ownership no longer reaches it.
- No real-film accuracy or coverage claim follows from synthetic tests. No
  inference, training, film decoding, network requests, installation, deployment,
  commits, or unrelated test suites were run. Only the three owned files changed.

## Parent verification

The parent independently loaded only the original `player_index` function from
`ec4082e` into the current regression suite: five expected assertion failures,
zero execution errors. No working source was reverted. Evidence:
`/tmp/aim-player-index-parent-before.log`.

All six existing development jersey maps pass the new check, preserving all
8,073 track-to-player mappings exactly. Input hashes and per-file comparisons
are recorded in `/tmp/aim-player-index-cache.json`; all files remain unchanged.
This is mapping parity, not independent player-identity verification.

Broad offline worker/ML validation passes 512 tests with socket connections
forbidden, plus seven existing import-isolated rescan-safety tests in a fresh
interpreter (519 total). Broad log: `/tmp/aim-current-model-suite.log`.
