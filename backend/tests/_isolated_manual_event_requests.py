from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import event

from app.api import deps
from app.api.v1.routes.games import router as games_router
from app.models import Game, ManualEventRequest, Possession, ShotEvent, TeamMembership
from app.services import manual_event_requests
from tests._isolated_film_segment_requests import FilmSegmentRequestsTest


class ManualEventRequestsTest(FilmSegmentRequestsTest):
    def setUp(self):
        super().setUp()
        self.app.include_router(games_router)
        with self.Session() as db:
            game = Game(matchup="Synthetic", scheduled_at=datetime(2026, 1, 1), home_team_id=self.teams[0])
            db.add(game)
            db.commit()
            self.game_id = game.id
        self.base = f"/teams/{self.teams[0]}/film/{self.uploads[0]}"
        self.cases = [
            (f"/teams/{self.teams[0]}/games/{self.game_id}/possessions", {"label": "Manual"}, Possession),
            (self.base + "/events", {"t": 10, "team": "valley", "shot_type": "fg2", "made": True}, ShotEvent),
            (self.base + "/plays", {"t": 10, "team": "valley", "type": "oreb"}, ShotEvent),
        ]

    def test_create_replay_mismatch_new_keys_and_legacy(self):
        for url, payload, model in self.cases:
            body = {**payload, "client_request_id": str(uuid4())}
            first = self.client.post(url, json=body)
            self.assertEqual(first.status_code, 201, first.text)
            retry = self.client.post(url, json=body)
            self.assertEqual(retry.json(), first.json())
            changed = {**body, **({"label": "Different"} if model is Possession else {"t": 11})}
            self.assertEqual(self.client.post(url, json=changed).status_code, 409)
            for addition in ({**body, "client_request_id": str(uuid4())}, payload, payload):
                result = self.client.post(url, json=addition)
                self.assertEqual(result.status_code, 201, result.text)
                self.assertNotEqual(result.json()["id"], first.json()["id"])

    def test_hard_and_soft_deleted_targets(self):
        for url, payload, model in self.cases:
            body = {**payload, "client_request_id": str(uuid4())}
            target_id = self.client.post(url, json=body).json()["id"]
            with self.Session() as db:
                target = db.get(model, target_id)
                if model is ShotEvent:
                    target.status = "deleted"
                else:
                    db.delete(target)
                db.commit()
            self.assertEqual(self.client.post(url, json=body).status_code, 409)
            if model is ShotEvent:
                with self.Session() as db:
                    db.delete(db.get(model, target_id))
                    db.commit()
                self.assertEqual(self.client.post(url, json=body).status_code, 409)

    def test_invalid_possession_timestamps_do_not_reserve_request_identity(self):
        url, payload, model = self.cases[0]
        body = {**payload, "client_request_id": str(uuid4())}
        for timing in ({"video_start_second": -1}, {"video_end_second": 2 ** 31},
                       {"video_start_second": 15, "video_end_second": 12}):
            with self.subTest(timing=timing):
                response = self.client.post(url, json={**body, **timing})
                self.assertEqual(response.status_code, 422, response.text)
                with self.Session() as db:
                    self.assertEqual(db.query(ManualEventRequest).count(), 0)
                    self.assertEqual(db.query(model).count(), 0)
        body.update(video_start_second=12, video_end_second=15)
        first = self.client.post(url, json=body)
        replay = self.client.post(url, json=body)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(replay.status_code, 201, replay.text)
        self.assertEqual(replay.json()["id"], first.json()["id"])

    def test_swap_replay_current_events_and_legacy_bodies(self):
        url, payload, model = self.cases[1]
        target_id = self.client.post(url, json=payload).json()["id"]
        swap = self.base + "/events/swap-teams"
        body = {"client_request_id": str(uuid4())}
        self.assertEqual(self.client.post(swap, json=body).status_code, 200)
        with self.Session() as db:
            self.assertEqual(db.get(ShotEvent, target_id).team, "opponent")
            db.get(ShotEvent, target_id).t = 12
            db.commit()
        replay = self.client.post(swap, json=body)
        self.assertEqual(replay.status_code, 200, replay.text)
        with self.Session() as db:
            self.assertEqual(db.get(ShotEvent, target_id).team, "opponent")
            self.assertEqual(db.get(ShotEvent, target_id).t, 12)
        for kwargs in ({"json": {"client_request_id": str(uuid4())}}, {}, {"json": None}, {"json": {}}, {"json": {"client_request_id": None}}):
            self.assertEqual(self.client.post(swap, **kwargs).status_code, 200)
        with self.Session() as db:
            self.assertEqual(db.get(ShotEvent, target_id).team, "valley")
            self.assertEqual(db.query(ManualEventRequest).count(), 2)

    def test_validation_authorization_and_scopes(self):
        key = str(uuid4())
        for url, payload, model in self.cases:
            self.assertEqual(self.client.post(url, json={**payload, "client_request_id": "bad"}).status_code, 422)
            body = {**payload, "client_request_id": key}
            self.assertEqual(self.client.post(url, json=body).status_code, 201)
            self.app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.users[1])
            self.assertEqual(self.client.post(url, json=body).status_code, 403)
            self.app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.users[0])
        with self.Session() as db:
            db.add(TeamMembership(user_id=self.users[1], team_id=self.teams[0], role="coach"))
            db.commit()
        self.app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.users[1])
        for url, payload, model in self.cases:
            self.assertEqual(self.client.post(url, json={**payload, "client_request_id": key}).status_code, 201)
        self.assertEqual(self.client.post(self.base + "/events", json={**self.cases[1][1], "t": 1000, "client_request_id": str(uuid4())}).status_code, 422)

    def test_atomic_insert_failure_and_retry(self):
        for url, payload, model in self.cases:
            body = {**payload, "client_request_id": str(uuid4())}

            def fail(connection, cursor, statement, parameters, context, executemany):
                if statement.startswith(f"INSERT INTO {model.__tablename__} ("):
                    raise RuntimeError("Synthetic failure")

            event.listen(self.engine, "before_cursor_execute", fail)
            try:
                self.assertEqual(self.client.post(url, json=body).status_code, 500)
            finally:
                event.remove(self.engine, "before_cursor_execute", fail)
            with self.Session() as db:
                self.assertEqual(db.query(ManualEventRequest).filter_by(client_request_id=body["client_request_id"]).count(), 0)
            self.assertEqual(self.client.post(url, json=body).status_code, 201)

    def test_concurrent_create_and_swap(self):
        for url, payload, model in self.cases:
            body = {**payload, "client_request_id": str(uuid4())}
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda unused: self.client.post(url, json=body), range(2)))
            self.assertEqual([result.status_code for result in results], [201, 201])
            self.assertEqual(results[0].json()["id"], results[1].json()["id"])
        body = {"client_request_id": str(uuid4())}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda unused: self.client.post(self.base + "/events/swap-teams", json=body), range(2)))
        self.assertEqual([result.status_code for result in results], [200, 200])
        with self.Session() as db:
            self.assertTrue(all(target.team == "opponent" for target in db.query(ShotEvent)))

    def test_service_scope_and_transaction_rollback(self):
        key = uuid4()
        identities = [
            (self.users[0], self.teams[0], 1, "swap_event_teams"),
            (self.users[1], self.teams[0], 1, "swap_event_teams"),
            (self.users[0], self.teams[1], 1, "swap_event_teams"),
            (self.users[0], self.teams[0], 2, "swap_event_teams"),
            (self.users[0], self.teams[0], 1, "add_film_play"),
        ]
        for identity in identities:
            with self.Session() as db:
                record, replay = manual_event_requests.reserve(db, *identity, key, {})
                self.assertIsNotNone(record)
                self.assertIsNone(replay)
                db.commit()
        with self.Session() as db:
            record, replay = manual_event_requests.reserve(db, *identities[0], key, {})
            self.assertTrue(replay)
            self.assertEqual(db.query(ManualEventRequest).count(), 5)
        transient = uuid4()
        with self.Session() as db:
            manual_event_requests.reserve(db, *identities[0], transient, {})
            db.rollback()
        with self.Session() as db:
            record, replay = manual_event_requests.reserve(db, *identities[0], transient, {})
            self.assertIsNotNone(record)
            self.assertIsNone(replay)

    def test_schema_and_swap_validation(self):
        table = ManualEventRequest.__table__
        self.assertEqual([column.name for column in table.primary_key],
                         ["created_by_id", "team_id", "resource_id", "operation", "client_request_id"])
        self.assertEqual(table.c.operation.type.length, 32)
        self.assertEqual(table.c.fingerprint.type.length, 64)
        for column in (table.c.possession_id, table.c.event_id):
            self.assertTrue(column.nullable)
            self.assertTrue(column.unique)
            self.assertEqual(next(iter(column.foreign_keys)).ondelete, "SET NULL")
        for body in ({"client_request_id": "bad"}, {"client_request_typo": str(uuid4())}, [], "bad", 123):
            self.assertEqual(self.client.post(self.base + "/events/swap-teams", json=body).status_code, 422)

    def test_replay_uses_current_target_and_preserves_provenance(self):
        for url, payload, model in self.cases:
            body = {**payload, "client_request_id": str(uuid4())}
            target_id = self.client.post(url, json=body).json()["id"]
            with self.Session() as db:
                target = db.get(model, target_id)
                if model is Possession:
                    self.assertEqual((target.source, target.review_status, target.created_by_id),
                                     ("manual", "confirmed", self.users[0]))
                    target.label = "Edited"
                else:
                    self.assertEqual((target.status, target.original, target.updated_by_id),
                                     ("fixed", None, self.users[0]))
                    if target.type == "shot":
                        self.assertEqual(target.point_value_source, "manual")
                    target.t = 15
                db.commit()
            replay = self.client.post(url, json=body)
            self.assertEqual(replay.status_code, 201)
            self.assertEqual(replay.json()["id"], target_id)
            self.assertEqual(replay.json()["label" if model is Possession else "t"],
                             "Edited" if model is Possession else 15)

    def test_swap_failed_commit_rolls_back_toggle_and_key(self):
        url, payload, model = self.cases[1]
        target_id = self.client.post(url, json=payload).json()["id"]
        body = {"client_request_id": str(uuid4())}

        def fail(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("UPDATE shot_event"):
                raise RuntimeError("Synthetic swap failure")

        event.listen(self.engine, "before_cursor_execute", fail)
        try:
            self.assertEqual(self.client.post(self.base + "/events/swap-teams", json=body).status_code, 500)
        finally:
            event.remove(self.engine, "before_cursor_execute", fail)
        with self.Session() as db:
            self.assertEqual(db.get(ShotEvent, target_id).team, "valley")
            self.assertEqual(db.query(ManualEventRequest).count(), 0)
        self.assertEqual(self.client.post(self.base + "/events/swap-teams", json=body).status_code, 200)
