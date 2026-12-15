# Transitive team consistency in offline track stitching

Pairwise stitching already rejected opposite-team player endpoints. It still
accepted `team 0 -> unsure -> team 1`: each edge passed independently, and
rebuilding chose a majority team for the entire contradictory chain. The same
problem occurred when two independently formed components met through unsure
endpoints. Downstream jersey grouping now rejects such inputs, but that alone
did not prevent the stitcher from creating them or its rebuilt track metadata
from hiding the contradiction.

Accepted links now carry their component's known player-team evidence. A link
is skipped if merging those components would introduce two different known
teams. This does not infer a team for an unsure endpoint, alter candidate scores,
or relax alternative-match/crowding gates. Valid same-team/unsure chains and
all-unsure chains remain joinable. Rebuild also rejects a contradictory supplied
map rather than publishing majority-voted team metadata. Existing artifacts are
not rewritten or retrospectively validated.

Six synthetic tests exercise the actual candidate, stitch, and rebuild functions.
Before changes, four assertions/subtests failed: both candidate-cost orders of
the three-track bridge, the two-component bridge, and invalid-map rebuild.
Known-same-team, all-unsure, and direct-opponent controls passed before and after.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest ml.tools.test_stitch_team_integrity -v
```

This enforces consistency with declared team groups, not their real-world
correctness. Incorrect upstream groups can still misidentify or fragment people.
No film inference, appearance extraction, historical-cache replay, training,
threshold tuning, or basketball-accuracy measurement was performed.
