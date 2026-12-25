# Segment request recovery contract

`POST /teams/{team_id}/film/{upload_id}/segments` accepts optional UUID
`client_request_id` alongside `start_second`, `end_second`, `label`, and `notes`.
`POST /teams/{team_id}/film/{upload_id}/segments/{segment_id}/publish` accepts an
optional JSON object `{ "client_request_id": "<uuid>" }`. No body, JSON null,
`{}`, and a null key retain legacy unconditional creation. Invalid UUIDs or
non-object publish bodies return 422. Existing response schemas are unchanged.

Generate and retain one key per intentional operation, before sending; retry
the exact payload and key after timeouts or response loss. Matching retries
return 201 and the original resource ID, not a second insert. An explicitly
omitted nullable create field equals null. UUID spelling is normalized.
Different payloads on the same scoped key return 409, as do deleted results;
do not automatically rotate keys on conflict. A deliberate new operation uses
a fresh key, even for identical ranges or republishing the same segment.

Identity is actor + team + upload + operation + UUID. Publish fingerprints the
path segment ID, not mutable segment metadata; create fingerprints all create
fields except the key. Retries return the existing resource's current read
representation, not a historical JSON snapshot. Publish retries do not relink
possessions; stats are hydrated as on the original response. A deleted source
segment does not prevent replay of a still-existing published clip. Replays
validate the saved result's range against the current upload duration; if the
duration has shrunk below that result, replay returns 400 without inserting
anything. Publication replays validate the original clip, not an edited source
segment, because replay must recover the original publication rather than
publish today's edited bounds. Current membership remains required; new operations retain upload ownership, foreign
segment, and range checks. Result deletion uses SET NULL tombstones. Upload IDs
are retained as scalar identity (no upload FK), so source deletion cannot erase
or block the ledger. Actor/team FKs follow the existing RESTRICT ledger pattern.

Local migration `0021` depends only on `0020`; it is authored, not applied to any
application database. Tests execute its upgrade/downgrade only against a
disposable synthetic SQLite database. Run from backend:
`./.venv/bin/python -m unittest tests.test_film_segment_requests`.

Reservation and result insert commit atomically. A unique composite primary key
arbitrates concurrent requests; failed writes roll back the reservation.
SQLite tests use file-backed independent sessions with foreign keys enabled and
a bounded busy timeout. They verify races but do not prove PostgreSQL behavior.
PostgreSQL's normal READ COMMITTED unique-insert conflict/requery behavior is
the intended production path; no live PostgreSQL, alternate isolation levels,
lock timeouts, or serialization failures are exercised. Transient DB errors
propagate rather than becoming false replay success; retry the same key.
