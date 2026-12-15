# Reject contradictory stitched player groups

The offline `join_players` stage previously accepted a stitch map placing one
known team-0 track and one known team-1 track in the same player identity.
With a confident jersey on the first track, both tracks were published as
`0#12`. Reversing track insertion order published both as `1#12`, even though
the per-track team evidence had not changed.

The number-weighting stage now rejects a stitched group containing more than
one known team group with a clear `ValueError`. It does not use encounter order
to resolve contradictory evidence, split the group heuristically, or silently
choose one team's tracks. Known-plus-`unsure` inheritance and separate opposing
players with the same number preserve existing behavior. Numeric thresholds,
number voting, overlap rules, and color grouping are unchanged.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest ml.tools.test_jersey_group_integrity -v
```

Seven synthetic tests include both input orders, consistent groups, unsure
inheritance, separate opposing identities, empty inputs, input preservation,
and actual CLI preservation of an existing temporary output artifact.
Three assertions/subtests fail against the original implementation; all pass
after the guard. No film, inference, model training, or real artifacts are used.

## Limits

The full offline grouping call fails on contradictory input. `cmd_players`
writes its result only after this call succeeds, so this failure does not
overwrite an existing player artifact. The old artifact is not thereby
certified current or correct. No historical artifacts are repaired, and the
guard does not determine whether a stitch or a color label caused the conflict.
This is metadata consistency, not proof of physical player identity or measured
recognition accuracy. It does not enable player-level production statistics.
