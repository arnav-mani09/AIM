# Worker point-value availability

## Publication contract

`worker/shot_events.py` publishes event payload version 5. Shot events include
`point_value_source: "model"` and one of `fg2`, `fg3`, `fg_unknown`, or `ft`.
The source identifies the publisher, not calibrated certainty or human review.
Without film, after classification failure, or without a supported point-value
call, a field goal remains `fg_unknown`; it is not silently assigned two points.
Free throws retain their independently classified one-point kind.

Unknown field goals retain their observed attempt and make outcomes. The worker
box score reports `fg_unknown_a`, `fg_unknown_m`, `pts_known`, nullable `pts`,
`point_coverage`, and `fg_value_coverage`. An unknown make makes exact points
unavailable; an unknown miss alone does not. Known makes and free throws still
contribute to the labeled known subtotal. Deleted/hidden events do not contribute.

Classification still operates on copied shot dictionaries. A failed batch does
not publish partial geometry or changed shooter identity. Malformed rim geometry
is rejected per shot, allowing unrelated valid classifications to survive.
Possession inputs and independent rebound/turnover coverage remain intact;
assists and steals remain hidden. Diagnostics retain exception types, not private
source URLs or exception payloads.

## Regression verification

`worker/test_shot_events.py` covers no-film behavior, unresolved and valid mixed
shots, rerun version/source consistency, invalid classifier results, rollback,
private diagnostic redaction, possession coverage, unknown makes/misses, and
hidden/deleted controls. `ml/tools/test_point_geometry_integrity.py` retains the
valid-three-point controls while requiring rejected geometry to remain unknown.
The previous two-point assertions produced seven failing checks against the new
publication contract; only their expected unknown kinds were changed.

Final local verification on December 10, 2026:

- Combined ML-tools and worker discovery: **579 tests pass** under OS-level
  network denial. The import-isolated `test_rim_rescan_safety` suite is run
  separately to avoid module-stub contamination; its **7 tests pass**.
- Backend full discovery: see `backend/docs/point-value-availability.md` for the
  cross-view and migration checks and the release requirements.

Reproduce the combined run from the repository root with
`PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=ml/tools ml/.venv/bin/python`, using
`unittest.TestLoader().discover("ml/tools", pattern="test_*.py")`, excluding
`test_rim_rescan_safety.*`, then loading each `worker/test_*.py` as its `worker`
package module. Wrap execution with
`sandbox-exec -p '(version 1) (allow default) (deny network*)'`.

## Limits and release requirements

These are synthetic correctness and compatibility tests, not measured basketball
accuracy, full-game detection recall, deployment equivalence, or new footage
validation. No inference, training, real-film decoding, live migration, or worker
deployment was performed. Existing caches are not refreshed by these changes.

Deploy compatible readers and database migration **0018** before enabling the
version-5 worker. Follow `backend/docs/point-value-availability.md`; older readers
may reject the new event kind or mishandle nullable totals. A source push is not
proof of a completed coordinated rollout.
