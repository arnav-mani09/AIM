# Short-occlusion make experiment — 2026-12-29

## Decision: do not promote simple crossing interpolation

`ml/tools/make_sampling_eval.py` is a standalone, standard-library synthetic
diagnostic. The worker does not import it. No production rule, threshold,
track, label, checkpoint, score or training input changed. This is a rejected
candidate experiment, not a model accuracy improvement.

The motivation is the visible Mitty putback investigation described in
`mitty_point_error_3784_20261229.md`. This experiment does **not** read that
film/cache or use it as certified truth. It uses normalized, constructed paths
to test the mechanism before risking a production change.

## Reproduction

```sh
PYTHONDONTWRITEBYTECODE=1 /usr/bin/sandbox-exec \
  -p '(version 1)(allow default)(deny network*)' \
  ml/.venv/bin/python -B -m ml.tools.make_sampling_eval --max-gap 0.35

PYTHONDONTWRITEBYTECODE=1 /usr/bin/sandbox-exec \
  -p '(version 1)(allow default)(deny network*)' \
  ml/.venv/bin/python -B -m unittest ml.tools.test_make_sampling_eval -v
```

The command prints JSON to stdout, records the current production rule hash,
and never writes a result or edits inputs. The explicit 0.35-second gap is an
experimental setting, **not** a tuned production threshold or inferred missing
frame rate. Input paths are copied; hypothetical samples are tagged and never
written to detector tracks. Existing source timestamps are not rewritten.

## Candidate and controls

The candidate inserts at most one hypothetical point where a short descending
segment from an in-net observation crosses the existing `UNDER_NET` line.
It requires fixed rim geometry and the existing lateral `NET_EXIT_X` bound,
then invokes unchanged `shots.decide` on the copied path. The existing veto
code is retained, but that alone does **not** preserve veto behavior.

| Constructed case | Intended outcome | Production rule | Crossing candidate |
| --- | --- | --- | --- |
| Dense descending basket | make | make | make |
| Same basket, two samples absent | make | miss | make |
| Observed sideways excursion | miss | miss | miss |
| Upward bounce | miss | miss | **make** |
| Sideways escape | miss | miss | **make** |
| Long unobserved gap | miss | make | make |
| Upward held ball | miss | miss | miss |
| Off-center crossing | miss | miss | miss |
| Hidden ball identity switch | miss | miss | **make** |
| Changed rim geometry | miss | miss | miss |

These are constructed intended outcomes, not independently reviewed real-film
labels. In particular, the long gap and hidden identity switch illustrate
unobservable alternatives, not proof that an identical real path was a miss.
Do not interpret two versus four mismatches as estimated basketball error
rates. The fixture mix is deliberate and does not represent deployment.

### Why retaining the veto code is insufficient

The inserted crossing occurs around 0.239 seconds; the first actual below-net
sample is at 0.5. The production rule measures bounce/drift windows from the
selected exit. Moving that anchor earlier makes a bounce at 0.7 fall outside
the 0.4-second window and an escape at 0.6 outside the 0.3-second window.
Thus an apparently small interpolation can remove observed negative evidence
without deleting any veto code. The tests deliberately preserve this failed
experiment, rather than change expectations to call the misses correct.

A hidden ball switch can have exactly the same observed coordinate sequence
as the sparse positive. A coordinate-only crossing rule cannot distinguish
them. Fixed rim consistency blocks one source of error, not ball identity.
The existing terminal-disappearance fallback also accepts the constructed
long-gap scenario even when no new crossing is inserted; that behavior is
reported separately, not blamed on the candidate.

## Next bounded accuracy work

1. Preserve real observed exit-time anchors for all post-exit vetoes when
   evaluating any future crossing hypothesis; test both observed and proposed
   crossing times explicitly. Do not insert an ordinary detector observation
   and assume downstream semantics remain intact.
2. Require stronger ball-path/identity evidence or abstain when a gap permits
   multiple plausible flights. The current shot path has no certified ball
   identity guarantee; do not pretend an extra coordinate threshold adds one.
3. Extend source-bound, visibly reviewed make/miss sequences, especially net
   occlusion, rim-out and putback negatives, before estimating a recall gain.
4. Keep recording/game-clock alignment, player attribution and detector-label
   completeness as separate gates. A better aggregate score can still conceal
   wrong baskets or wrong players.

No inference, film decoding, network, training, paid compute or live-state
operations are needed for this experiment. Its useful result is rejecting an
unsafe shortcut before it reaches coach-visible box scores.
