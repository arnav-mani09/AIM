# Empty offline stitching results

Stitching can legitimately find no player tracks or no accepted joins. The CLI
previously failed on an empty track summary (`median([])`), preventing publication
of an otherwise valid empty result. Review-sheet generation also opened video
when no joins were selected, then failed on the empty tile list.

Empty summaries now report zero tracks with unavailable (`None`) duration median
and observation-share statistics, rather than inventing measured zero-valued
statistics. Populated summaries retain existing values. The CLI can write an
empty mapping and rebuilt track document while preserving any original empty
frames. Nonpositive review counts or empty join lists return no sheets without
opening film or writing images.

```sh
sandbox-exec -p '(version 1) (allow default) (deny network*)' \
  env PYTHONDONTWRITEBYTECODE=1 ml/.venv/bin/python \
  -m unittest ml.tools.test_stitch_empty_results -v
```

Five synthetic tests reproduce three failing assertions/subtests and two errors
before the changes. All pass afterward. This distinguishes an empty model
result from a tooling crash; it does not certify that an empty detection result
is accurate or that decoding was complete. No real video, inference, training,
network access, or historical artifact modifications are involved.
