# Point-value provenance resolver foundation

`app.services.point_value_provenance.resolve_point_value(event)` is a read-only,
independent projection for dicts and existing `ShotEvent` objects. It returns
exactly `shot_type` (`fg2 | fg3 | fg_unknown | ft`) and `point_value_source`
(`model | manual | legacy_unresolved`). Nothing imports it into production;
there is no schema, migration, backfill, reducer, or API change here. The proposal
in `ml/docs/unknown_point_value_contract.md` remains a separate integration task.

## Resolution order

1. Reject unsupported current kinds or non-null sources with `ValueError`.
   Missing/null kind and play sentinel `none` are not shots. This resolver does
   not filter plays, deleted events, teams, or makes; callers must select shots.
2. Explicit `model`/`manual` preserves every supported kind, including unknown.
   Source does not invent a value. Explicit `legacy_unresolved` projects every
   FG to unknown; FT remains FT with that explicit source.
3. Without an explicit source, a present `original=None` preserves the current
   kind as manual. This is the existing hand-add route's shape, not a conclusion
   from status/confidence. Missing original is **not** equivalent to null.
   An unset transient ORM original is also missing, even though its descriptor
   returns None. A persisted SQL NULL is the established manual-add convention;
   an external export that substitutes null for missing has destroyed evidence
   and must not be passed off as that convention.
4. A supported, non-null immutable original kind different from today's kind
   identifies a manual value correction. Same-value human selection cannot be
   recovered; it requires a new explicit `manual` source.
5. Preserve legacy FT and fg3 as model calls (the worker never used fg3 as its
   unavailable-value default). This preserves a call, not its accuracy.
6. Preserve unchanged legacy fg2 only with the recognized per-row signature
   below. Otherwise return unknown/legacy_unresolved. Empty/missing original
   fields and incomplete/unrecognized evidence are insufficient, not errors.
   Malformed non-null original containers or unsupported non-null original kinds
   are rejected, not interpreted as human corrections. Explicit new sources
   take precedence and do not inspect historical original contents.

The resolver never writes current fields, nested JSON, or `original`, including
on an ORM object. ORM attribute reads may invoke normal SQLAlchemy lazy loading;
the resolver creates no session and performs no database queries itself.

## Inspected producer evidence

Inspection used checked-in code, fixtures, and local git history only:

| Evidence | Consequence |
| --- | --- |
| `c45bb34`, `worker/shot_events.py`, version 1 | Every FG was fg2 with type part 0.3. No positive classification evidence. |
| `f73c0b0`, worker version 2 and `ml/tools/three_point.py` | Adapter stores original per-row parts and `detail.margin`, `arc_source`, `take`, but **not points**. Recognized sources are `own frame`, `game average`, and margin-less `behind basket`. |
| `e429088`, worker version 3 | Adds court coordinates/zones, which are not independent point-value proof. |
| `a6c5f17`, classifier and worker version 4 | Includes `no takeoff`: heuristic can make a real 2/3 call without margin. |
| `40139b0` and its parent, worker | Before transactional classification, failure could leave stale geometry while clearing points. Type part 0.3 identifies failure; geometry alone is unsafe. |
| `1d6a3fd`, classifier and worker | No-ball-path no-takeoff returns None; invalid arc/rim stays unclassified. Version remains 4, so version alone cannot identify semantics. |
| `worker/test_shot_events.py`, `ShotClassificationFailureTest` | Synthetic failure fixture has fallback fg2/0.3; successful fixture has own-frame finite margin and 0.95. |
| `backend/tests/test_shot_events.py`, `DRAFT`, `DRAFT_PLAYS` | Version-1/4 fg2 fixtures with no type-classification part cannot prove a two, even when coordinates/zone are present. |
| `backend/app/services/shot_events.py`, `_row`, `apply_patch`, `swap_teams`; `backend/app/api/v1/routes/film.py`, `add_shot_event` | Original captures version/parts/detail unchanged. Team-only edits and swaps can produce fixed status; manual additions use original=None. |

Recognized unchanged-two evidence requires **all** of:

- Original kind fg2 and integer producer version 2, 3, or 4 (not bool/string).
- Dict parts/detail and a finite numeric type part in the known call range.
- `own frame` or `game average`, finite numeric margin at most 0.5, and the
  producer's rounded confidence formula: `0.55 + 0.4 * min(1, abs(margin)/3)`,
  capped at 0.85 for game average. The producer stores margin rounded to one
  decimal before calculating this part. The fg2 boundary permits positive
  on-line margins up to 0.5; it is not simply margin <= 0.
- Alternatively, `behind basket` or `no takeoff` with an explicitly null margin
  and type part exactly 0.6. The latter distinguishes a call from a completed
  but unresolved no-takeoff row (0.5). The former preserves a historical actual
  call even though the modern classifier now rejects invalid arcs instead.

Fallback parts 0.3 (no film/failure) and 0.5 (completed without value) always
remain unresolved for unchanged fg2, even with leftover recognized geometry.
Aggregate confidence, type confidence alone, status fixed/confirmed, updater,
team changes/swaps, upload diagnostics/version, zone/coordinates, and an ad hoc
`points` field are not enough. Future versions/sources are not automatically
trusted. No signature can authenticate forged JSON or certify correctness;
these are deliberately narrow producer-format recognizers, not ground truth.

## Validation and boundaries

Run in the existing backend environment:

```sh
cd backend
.venv/bin/python -m unittest tests.test_point_value_provenance -v
```

Tests encode synthetic historical shapes from the inspected fixtures/history,
including stale failure metadata, both fallback parts, all recognized producer
versions, legitimate margin-less calls, ambiguous same-value fixes, explicit
new sources, invalid enums, missing versus null original, unchanged originals,
and real unpersisted ORM objects without the proposed provenance attribute.
They do not inspect a live database, invoke a worker/classifier, read film,
perform inference, or establish detection/classification accuracy. No accuracy
improvement is claimed. Production adoption needs separate validation, explicit
source persistence, schema/API changes, and consumers that retain unknown FGs.
