import os
import hashlib
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from botocore.exceptions import ClientError
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import film
from app.models import Base, Game, GameUpload, ShotEvent, Team, User
from app.schemas.game_upload import FilmUploadStart
from app.services import shot_events


class FilmUploadCreationTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False)
        self.db = self.Session()
        self.addCleanup(self.db.close)
        team = Team(name="Valley")
        user = User(email="coach@example.com", hashed_password="x")
        self.db.add_all([team, user])
        self.db.commit()
        self.team_id, self.user_id = team.id, user.id
        self.app = FastAPI()
        self.app.include_router(film.router, prefix="/api/v1")

        def get_db():
            with self.Session() as session:
                yield session

        self.app.dependency_overrides[deps.get_db_session] = get_db
        self.app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.user_id)
        self.app.dependency_overrides[deps.require_team_membership] = lambda: True
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.url = f"/api/v1/teams/{self.team_id}/film/uploads"
        self.payload = dict(title="Game", filename="game.mp4", content_type="video/mp4",
                            size_bytes=film.FILM_PART_BYTES + 10, client_request_id=str(uuid4()))
        self.create = self.mock(patch.object(film.storage, "create_multipart_upload", return_value="multipart-1"))
        self.mock(patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden")))

    def mock(self, patcher):
        mocked = patcher.start()
        self.addCleanup(patcher.stop)
        return mocked

    def test_lost_creation_response_replays_committed_row(self):
        first = self.client.post(self.url, json=self.payload)
        replay = self.client.post(self.url, json=self.payload)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(replay.status_code, 201, replay.text)
        self.assertEqual(first.json(), replay.json())
        self.assertEqual(self.db.query(GameUpload).count(), 1)
        self.create.assert_called_once()

    def test_legacy_clients_create_distinct_uploads(self):
        self.payload.pop("client_request_id")
        first = self.client.post(self.url, json=self.payload)
        second = self.client.post(self.url, json=self.payload)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(second.status_code, 201, second.text)
        self.assertNotEqual(first.json()["upload"]["id"], second.json()["upload"]["id"])
        self.assertEqual(self.db.query(GameUpload).count(), 2)
        self.assertEqual(self.create.call_count, 2)

    def test_null_key_is_legacy(self):
        self.payload["client_request_id"] = None
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 201)
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 201)
        self.assertEqual(self.db.query(GameUpload).count(), 2)
        self.assertTrue(all(row.events_info is None for row in self.db.query(GameUpload)))

    def test_invalid_uuid_is_rejected_before_storage(self):
        for invalid in ("bad-id", "", 123, {}):
            with self.subTest(invalid=invalid):
                response = self.client.post(self.url, json={**self.payload, "client_request_id": invalid})
                self.assertEqual(response.status_code, 422, response.text)
        self.create.assert_not_called()
        self.assertEqual(self.db.query(GameUpload).count(), 0)

    def test_hash_covers_full_validated_payload_and_normalizes_defaults(self):
        self.payload["title"] = "Gáme 🏀"
        first = self.client.post(self.url, json=self.payload)
        self.assertEqual(first.status_code, 201, first.text)
        upload = self.db.get(GameUpload, first.json()["upload"]["id"])
        canonical = FilmUploadStart(**self.payload).model_dump(mode="json", exclude={"client_request_id"})
        expected_hash = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":"),
                                                  ensure_ascii=True).encode("utf-8")).hexdigest()
        self.assertEqual(upload.events_info, {"film_upload_request": {
            "id": self.payload["client_request_id"], "sha256": expected_hash}})
        canonical["client_request_id"] = self.payload["client_request_id"].upper()
        replay = self.client.post(self.url, json=dict(reversed(list(canonical.items()))))
        self.assertEqual(first.json(), replay.json())
        self.assertNotIn("events_info", replay.json()["upload"])
        self.assertNotIn("film_upload_request", replay.text)
        self.assertNotIn("sha256", replay.text)
        self.create.assert_called_once()

    def test_each_changed_creation_field_conflicts(self):
        game = Game(matchup="Valley vs Away", scheduled_at=datetime(2026, 1, 1), home_team_id=self.team_id)
        self.db.add(game)
        self.db.commit()
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 201)
        for field, value in dict(title="Other", notes="note", game_id=game.id, filename="other.mp4",
                                 content_type="video/quicktime", size_bytes=1, valley_jersey="white",
                                 opponent_jersey="blue").items():
            with self.subTest(field=field):
                response = self.client.post(self.url, json={**self.payload, field: value})
                self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.db.query(GameUpload).count(), 1)
        self.create.assert_called_once()

    def test_same_key_scoped_to_user_and_team(self):
        first = self.client.post(self.url, json=self.payload)
        other_user = User(email="other@example.com", hashed_password="x")
        other_team = Team(name="Other")
        self.db.add_all([other_user, other_team])
        self.db.commit()
        self.user_id = other_user.id
        second = self.client.post(self.url, json=self.payload)
        other_url = f"/api/v1/teams/{other_team.id}/film/uploads"
        third = self.client.post(other_url, json=self.payload)
        for response in (first, second, third):
            self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(len({response.json()["upload"]["id"] for response in (first, second, third)}), 3)
        self.assertEqual(self.client.post(other_url, json=self.payload).json(), third.json())
        self.assertEqual(self.create.call_count, 3)
        self.assertEqual(self.db.query(GameUpload).count(), 3)

    def test_membership_is_required_even_for_replay(self):
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 201)
        del self.app.dependency_overrides[deps.require_team_membership]
        response = self.client.post(self.url, json=self.payload)
        self.assertEqual(response.status_code, 403, response.text)
        self.create.assert_called_once()

    def test_explicit_foreign_or_missing_game_is_rejected(self):
        other_team = Team(name="Other")
        self.db.add(other_team)
        self.db.flush()
        game = Game(matchup="Foreign", scheduled_at=datetime(2026, 1, 1), home_team_id=other_team.id)
        self.db.add(game)
        self.db.commit()
        for key in (self.payload["client_request_id"], None):
            for game_id in (game.id, 99999):
                response = self.client.post(self.url, json={**self.payload, "client_request_id": key,
                                                           "game_id": game_id})
                self.assertEqual(response.status_code, 404, response.text)
        self.create.assert_not_called()
        self.assertEqual(self.db.query(GameUpload).count(), 0)

    def test_explicit_game_is_rechecked_on_replay(self):
        game = Game(matchup="Valley", scheduled_at=datetime(2026, 1, 1), home_team_id=self.team_id)
        self.db.add(game)
        self.db.commit()
        self.payload["game_id"] = game.id
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 201)
        game.home_team_id = None
        self.db.commit()
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 404)
        self.create.assert_called_once()

    def test_invalid_film_is_rejected_without_storage(self):
        for changes in ({"content_type": "text/plain"}, {"size_bytes": film.MAX_FILM_BYTES + 1},
                        {"size_bytes": 0}):
            response = self.client.post(self.url, json={**self.payload, **changes})
            self.assertIn(response.status_code, (400, 422), response.text)
        self.create.assert_not_called()

    def test_replay_after_completion_and_processing_preserves_current_status(self):
        first = self.client.post(self.url, json=self.payload).json()
        upload_id = first["upload"]["id"]
        with patch.object(film.storage, "list_parts", return_value=[
            {"part_number": 1, "size": film.FILM_PART_BYTES, "etag": "first"},
            {"part_number": 2, "size": 10, "etag": "last"},
        ]), patch.object(film.storage, "complete_multipart_upload") as complete, \
                patch.object(film, "_process_upload_async") as process:
            response = self.client.post(f"/api/v1/teams/{self.team_id}/film/{upload_id}/upload/complete")
            self.assertEqual(response.status_code, 200, response.text)
            complete.assert_called_once()
            process.assert_called_once_with(upload_id)
        for current_status in ("processing", "ready", "error"):
            upload = self.db.get(GameUpload, upload_id)
            upload.status = current_status
            upload.storage_upload_id = None
            self.db.commit()
            replay = self.client.post(self.url, json=self.payload)
            self.assertEqual(replay.status_code, 201, replay.text)
            self.assertEqual(replay.json()["upload"]["id"], upload_id)
            self.assertEqual(replay.json()["upload"]["status"], current_status)
            self.assertEqual(replay.json()["part_size"], first["part_size"])
            self.assertEqual(replay.json()["part_count"], first["part_count"])
        self.create.assert_called_once()

    def test_replay_refreshes_existing_orm_state_without_changing_team_fields(self):
        first = self.client.post(self.url, json=self.payload).json()
        cached = self.db.get(GameUpload, first["upload"]["id"])
        team = self.db.get(Team, self.team_id)
        team_fields = {column.name: getattr(team, column.name) for column in Team.__table__.columns}
        with self.Session() as other:
            other.get(GameUpload, cached.id).status = "ready"
            other.commit()
        self.assertEqual(cached.status, "uploading")
        self.app.dependency_overrides[deps.get_db_session] = lambda: self.db
        replay = self.client.post(self.url, json=self.payload)
        self.assertEqual(replay.json()["upload"]["status"], "ready")
        self.assertEqual(cached.status, "ready")
        self.db.refresh(team)
        self.assertEqual({column.name: getattr(team, column.name) for column in Team.__table__.columns}, team_fields)
        self.create.assert_called_once()

    def test_post_commit_response_failure_can_be_retried_without_provider_call(self):
        with patch.object(Session, "refresh", side_effect=RuntimeError("response lost after commit")):
            with self.assertRaisesRegex(RuntimeError, "response lost"):
                self.client.post(self.url, json=self.payload)
        self.assertEqual(self.db.query(GameUpload).count(), 1)
        replay = self.client.post(self.url, json=self.payload)
        self.assertEqual(replay.status_code, 201, replay.text)
        self.create.assert_called_once()

    def test_provider_failure_rolls_back_and_retry_can_create(self):
        self.create.side_effect = ClientError({"Error": {"Code": "InternalError"}}, "CreateMultipartUpload")
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 502)
        self.assertEqual(self.db.query(GameUpload).count(), 0)
        self.create.side_effect = None
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 201)
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 201)
        self.assertEqual(self.db.query(GameUpload).count(), 1)
        self.assertEqual(self.create.call_count, 2)

    def test_precommit_failure_can_orphan_storage_and_retry_calls_provider_again(self):
        with patch.object(Session, "commit", side_effect=RuntimeError("commit failed")):
            with self.assertRaisesRegex(RuntimeError, "commit failed"):
                self.client.post(self.url, json=self.payload)
        self.assertEqual(self.db.query(GameUpload).count(), 0)
        self.assertEqual(self.create.call_count, 1)
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 201)
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 201)
        self.assertEqual(self.db.query(GameUpload).count(), 1)
        self.assertEqual(self.create.call_count, 2)

    def test_load_events_preserves_intake_for_drafts_reviews_swaps_and_reruns(self):
        first = self.client.post(self.url, json=self.payload).json()
        upload = self.db.get(GameUpload, first["upload"]["id"])
        reserved = dict(upload.events_info["film_upload_request"])
        result = {"version": "v1", "events": [{"t": 1.0, "team": "valley", "shot_type": "fg2",
                                                "made": True, "confidence": 0.9}],
                  "film_upload_request": {"id": str(uuid4()), "sha256": "worker-forgery"}}
        for stage in ("initial", "draft replacement", "reviewed", "swapped"):
            if stage == "reviewed":
                self.db.query(ShotEvent).filter_by(upload_id=upload.id).first().status = "confirmed"
                self.db.flush()
            if stage == "swapped":
                shot_events.swap_teams(self.db, upload, self.user_id)
            shot_events.load_events(self.db, upload, result)
            self.db.commit()
            self.assertEqual(upload.events_info["film_upload_request"], reserved, stage)
            replay = self.client.post(self.url, json=self.payload)
            self.assertEqual(replay.status_code, 201, replay.text)
            self.assertEqual(replay.json()["upload"]["id"], upload.id)
        self.create.assert_called_once()

    def test_worker_cannot_introduce_intake_metadata_on_legacy_upload(self):
        self.payload.pop("client_request_id")
        upload_id = self.client.post(self.url, json=self.payload).json()["upload"]["id"]
        upload = self.db.get(GameUpload, upload_id)
        shot_events.load_events(self.db, upload, {"events": [], "film_upload_request": {"id": "forged"}})
        self.db.commit()
        self.assertNotIn("film_upload_request", upload.events_info)


class FilmUploadCreationConcurrencyTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.engine = create_engine(f"sqlite:///{directory.name}/creation.db", connect_args={"timeout": 5})
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False)
        with self.Session() as db:
            team = Team(name="Valley")
            user = User(email="coach@example.com", hashed_password="x")
            db.add_all([team, user])
            db.commit()
            self.team_id, self.user_id = team.id, user.id
        self.payload = dict(title="Game", filename="game.mp4", content_type="video/mp4", size_bytes=10,
                            client_request_id=str(uuid4()))
        network = patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden"))
        network.start()
        self.addCleanup(network.stop)

    def create_upload(self, payload):
        with self.Session() as db:
            db.query(Team).filter_by(id=self.team_id).one()
            try:
                return film.start_film_upload(self.team_id, FilmUploadStart(**payload), db,
                                              SimpleNamespace(id=self.user_id), True)
            except HTTPException as exc:
                return exc.status_code

    def concurrent_requests(self, conflicting=False):
        provider_entered = threading.Event()
        second_update_attempted = threading.Event()
        updates = []
        updates_lock = threading.Lock()

        def observe_update(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("UPDATE team SET name=team.name"):
                with updates_lock:
                    updates.append(statement)
                    if len(updates) == 2:
                        second_update_attempted.set()

        def create_storage(*args):
            provider_entered.set()
            self.assertTrue(second_update_attempted.wait(5), "Second session never attempted the team lock")
            return "multipart-1"

        event.listen(self.engine, "before_cursor_execute", observe_update)
        self.addCleanup(event.remove, self.engine, "before_cursor_execute", observe_update)
        second_payload = {**self.payload, "title": "Conflict"} if conflicting else self.payload
        with patch.object(film.storage, "create_multipart_upload", side_effect=create_storage) as create:
            with ThreadPoolExecutor(max_workers=2) as executor:
                first = executor.submit(self.create_upload, self.payload)
                self.assertTrue(provider_entered.wait(5), "First session never reached storage")
                second = executor.submit(self.create_upload, second_payload)
                first_result, second_result = first.result(timeout=10), second.result(timeout=10)
            create.assert_called_once()
        with self.Session() as db:
            self.assertEqual(db.query(GameUpload).count(), 1)
            self.assertEqual(db.get(Team, self.team_id).name, "Valley")
        if conflicting:
            self.assertEqual(second_result, 409)
        else:
            self.assertEqual(first_result.model_dump(), second_result.model_dump())

    def test_two_sessions_serialize_same_key_before_storage(self):
        self.concurrent_requests()

    def test_two_sessions_serialize_conflicting_payload_before_storage(self):
        self.concurrent_requests(conflicting=True)

    def test_sqlite_lock_timeout_fails_before_provider_and_allows_later_replay(self):
        with self.Session() as blocker, self.Session() as contender:
            contender.connection().exec_driver_sql("PRAGMA busy_timeout=1")
            blocker.connection().exec_driver_sql("UPDATE team SET name=name WHERE id=?", (self.team_id,))
            with patch.object(film.storage, "create_multipart_upload", return_value="multipart-1") as create:
                with self.assertRaises(OperationalError):
                    film.start_film_upload(self.team_id, FilmUploadStart(**self.payload), contender,
                                           SimpleNamespace(id=self.user_id), True)
                contender.rollback()
                create.assert_not_called()
                blocker.rollback()
                first = self.create_upload(self.payload)
                replay = self.create_upload(self.payload)
                self.assertEqual(first.upload.id, replay.upload.id)
                create.assert_called_once()
