from concurrent.futures import ThreadPoolExecutor
import importlib.util
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.api import deps
from app.api.v1.routes.film import create_segment, publish_segment_as_clip, router
from app.models import Base, Clip, FilmSegment, FilmSegmentRequest, GameUpload, Team, TeamMembership, User
from app.schemas.film_segment import FilmSegmentCreate, FilmSegmentPublish


class FilmSegmentRequestsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="aim-segment-requests-")
        self.addCleanup(directory.cleanup)
        self.engine = create_engine(f"sqlite:///{directory.name}/test.db", connect_args={"timeout": 10})
        self.addCleanup(self.engine.dispose)

        @event.listens_for(self.engine, "connect")
        def foreign_keys(connection, record):
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as db:
            db.add_all([User(email=f"segment-{index}@example.com", hashed_password="unused") for index in range(2)])
            db.add_all([Team(name=f"Team {index}") for index in range(2)])
            db.flush()
            self.users = [user.id for user in db.query(User).order_by(User.id)]
            self.teams = [team.id for team in db.query(Team).order_by(Team.id)]
            db.add(TeamMembership(user_id=self.users[0], team_id=self.teams[0], role="coach"))
            for team_id in self.teams:
                db.add(GameUpload(team_id=team_id, title="Film", storage_url="synthetic.mp4", duration_seconds=100))
            db.flush()
            self.uploads = [upload.id for upload in db.query(GameUpload).order_by(GameUpload.id)]
            db.commit()
        self.app = FastAPI()
        self.app.include_router(router)

        def get_db():
            with self.Session() as db:
                yield db

        self.app.dependency_overrides[deps.get_db_session] = get_db
        self.app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.users[0])
        self.client = TestClient(self.app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.url = f"/teams/{self.teams[0]}/film/{self.uploads[0]}/segments"
        self.payload = {"start_second": 10, "end_second": 20, "client_request_id": str(uuid4())}

    def segment(self, payload=None):
        response = self.client.post(self.url, json=payload or self.payload)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def publish_url(self, segment_id):
        return f"{self.url}/{segment_id}/publish"

    def counts(self):
        with self.Session() as db:
            return tuple(db.query(model).count() for model in (FilmSegment, Clip, FilmSegmentRequest))

    def test_create_replay_normalization_mismatch_and_fresh_keys(self):
        first = self.client.post(self.url, json=self.payload)
        retry = self.client.post(self.url, json={**self.payload, "client_request_id": self.payload["client_request_id"].upper(), "notes": None})
        self.assertEqual(first.status_code, 201)
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(first.json(), retry.json())
        self.assertNotIn("client_request_id", first.json())
        for field, value in (("start_second", 11), ("end_second", 21), ("label", "Other"), ("notes", "Other")):
            self.assertEqual(self.client.post(self.url, json={**self.payload, field: value}).status_code, 409)
        self.segment({**self.payload, "client_request_id": str(uuid4())})
        self.assertEqual(self.counts(), (2, 0, 2))

    def test_publish_replay_fresh_keys_and_segment_mismatch(self):
        segment_id = self.segment()
        payload = {"client_request_id": self.payload["client_request_id"]}
        with patch("app.api.v1.routes.film.link_clip_to_possessions") as link:
            first = self.client.post(self.publish_url(segment_id), json=payload)
            retry = self.client.post(self.publish_url(segment_id), json=payload)
        self.assertEqual(first.status_code, 201, first.text)
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(first.json(), retry.json())
        self.assertEqual(link.call_count, 1)
        other = self.segment({**self.payload, "client_request_id": str(uuid4())})
        self.assertEqual(self.client.post(self.publish_url(other), json=payload).status_code, 409)
        self.assertEqual(self.client.post(self.publish_url(segment_id), json={"client_request_id": str(uuid4())}).status_code, 201)
        self.assertEqual(self.counts(), (2, 2, 4))

    def test_deleted_results_are_durable_tombstones(self):
        segment_id = self.segment()
        key = {"client_request_id": str(uuid4())}
        response = self.client.post(self.publish_url(segment_id), json=key)
        with self.Session() as db:
            db.delete(db.get(Clip, response.json()["id"]))
            db.delete(db.get(FilmSegment, segment_id))
            db.commit()
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 409)
        self.assertEqual(self.client.post(self.publish_url(segment_id), json=key).status_code, 409)
        self.assertEqual(self.counts(), (0, 0, 2))

    def test_legacy_empty_null_and_empty_object_publish(self):
        payload = {"start_second": 10, "end_second": 20}
        segment_id = self.segment(payload)
        self.segment(payload)
        url = self.publish_url(segment_id)
        for kwargs in ({}, {"json": None}, {"json": {}}):
            self.assertEqual(self.client.post(url, **kwargs).status_code, 201)
        self.assertEqual(self.counts(), (2, 3, 0))

    def test_body_uuid_and_range_validation(self):
        segment_id = self.segment()
        for invalid in ("", "bad", 123, [], {}):
            self.assertEqual(self.client.post(self.url, json={**self.payload, "client_request_id": invalid}).status_code, 422)
            self.assertEqual(self.client.post(self.publish_url(segment_id), json={"client_request_id": invalid}).status_code, 422)
        for body in ([], "bad", 123):
            self.assertEqual(self.client.post(self.publish_url(segment_id), json=body).status_code, 422)
        self.assertEqual(self.client.post(self.publish_url(segment_id), content="{", headers={"Content-Type": "application/json"}).status_code, 422)
        for start, end, code in ((20, 10, 400), (10, 101, 400), (-1, 10, 422), (1.5, 10, 422)):
            self.assertEqual(self.client.post(self.url, json={"start_second": start, "end_second": end, "client_request_id": str(uuid4())}).status_code, code)
        self.assertEqual(self.counts(), (1, 0, 1))

    def test_auth_membership_foreign_upload_and_segment(self):
        segment_id = self.segment()
        self.app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.users[1])
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 403)
        self.assertEqual(self.client.post(self.publish_url(segment_id), json={"client_request_id": str(uuid4())}).status_code, 403)
        self.app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.users[0])
        foreign = f"/teams/{self.teams[0]}/film/{self.uploads[1]}/segments"
        self.assertEqual(self.client.post(foreign, json=self.payload).status_code, 404)
        with self.Session() as db:
            segment = FilmSegment(upload_id=self.uploads[1], start_second=10, end_second=20)
            db.add(segment)
            db.commit()
            foreign_id = segment.id
        self.assertEqual(self.client.post(self.publish_url(foreign_id), json={"client_request_id": str(uuid4())}).status_code, 404)
        self.assertEqual(self.counts(), (2, 0, 1))

    def test_scope_actor_upload_and_operation(self):
        self.segment()
        with self.Session() as db:
            db.add(TeamMembership(user_id=self.users[1], team_id=self.teams[0], role="coach"))
            upload = GameUpload(team_id=self.teams[0], title="Second", storage_url="second.mp4", duration_seconds=100)
            db.add(upload)
            db.commit()
            upload_id = upload.id
        self.app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.users[1])
        self.segment()
        url = f"/teams/{self.teams[0]}/film/{upload_id}/segments"
        self.assertEqual(self.client.post(url, json=self.payload).status_code, 201)
        self.assertEqual(self.counts(), (3, 0, 3))

    def test_unauthenticated_replay_and_invalid_publish_range(self):
        segment_id = self.segment()

        def unauthenticated():
            raise HTTPException(401, "Not authenticated")

        self.app.dependency_overrides[deps.get_current_user] = unauthenticated
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 401)
        self.app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.users[0])
        key = {"client_request_id": str(uuid4())}
        with self.Session() as db:
            db.get(FilmSegment, segment_id).end_second = 101
            db.commit()
        self.assertEqual(self.client.post(self.publish_url(segment_id), json=key).status_code, 400)
        self.assertEqual(self.counts(), (1, 0, 1))

    def test_publish_insert_failure_rolls_back_identity(self):
        segment_id = self.segment()
        key = {"client_request_id": str(uuid4())}

        def fail(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO clip ("):
                raise RuntimeError("Synthetic clip failure")

        event.listen(self.engine, "before_cursor_execute", fail)
        try:
            self.assertEqual(self.client.post(self.publish_url(segment_id), json=key).status_code, 500)
        finally:
            event.remove(self.engine, "before_cursor_execute", fail)
        self.assertEqual(self.counts(), (1, 0, 1))
        self.assertEqual(self.client.post(self.publish_url(segment_id), json=key).status_code, 201)

    def test_team_scope_and_unrelated_integrity_errors(self):
        self.segment()
        with self.Session() as db:
            db.add(TeamMembership(user_id=self.users[0], team_id=self.teams[1], role="coach"))
            db.commit()
        url = f"/teams/{self.teams[1]}/film/{self.uploads[1]}/segments"
        self.assertEqual(self.client.post(url, json=self.payload).status_code, 201)
        self.assertEqual(self.counts(), (2, 0, 2))
        with self.Session() as db:
            with self.assertRaises(IntegrityError):
                create_segment(self.teams[0], self.uploads[0], FilmSegmentCreate(**self.payload), db, SimpleNamespace(id=-1), None)
            self.assertFalse(db.in_transaction())
        self.assertEqual(self.counts(), (2, 0, 2))

    def test_publish_replay_uses_original_result_not_edited_source(self):
        segment_id = self.segment()
        key = {"client_request_id": str(uuid4())}
        first = self.client.post(self.publish_url(segment_id), json=key)
        with self.Session() as db:
            segment = db.get(FilmSegment, segment_id)
            segment.label = "Changed"
            segment.end_second = 101
            db.commit()
        retry = self.client.post(self.publish_url(segment_id), json=key)
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(first.json(), retry.json())
        with self.Session() as db:
            db.delete(db.get(FilmSegment, segment_id))
            db.commit()
        self.assertEqual(self.client.post(self.publish_url(segment_id), json=key).status_code, 201)
        self.assertEqual(self.counts(), (0, 1, 2))

    def test_replay_rechecks_saved_result_against_current_duration(self):
        segment_id = self.segment()
        key = {"client_request_id": str(uuid4())}
        publication = self.client.post(self.publish_url(segment_id), json=key)
        self.assertEqual(publication.status_code, 201, publication.text)
        with self.Session() as db:
            db.get(GameUpload, self.uploads[0]).duration_seconds = 15
            db.commit()
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 400)
        self.assertEqual(self.client.post(self.publish_url(segment_id), json=key).status_code, 400)
        self.assertEqual(self.counts(), (1, 1, 2))
        with self.Session() as db:
            db.get(GameUpload, self.uploads[0]).duration_seconds = 100
            db.commit()
        self.assertEqual(self.client.post(self.url, json=self.payload).json()["id"], segment_id)
        self.assertEqual(self.client.post(self.publish_url(segment_id), json=key).json()["id"], publication.json()["id"])
        self.assertEqual(self.counts(), (1, 1, 2))

    def test_insert_and_commit_failures_rollback_reservation(self):
        def fail(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO film_segment ("):
                raise RuntimeError("Synthetic failure")

        event.listen(self.engine, "before_cursor_execute", fail)
        try:
            self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 500)
        finally:
            event.remove(self.engine, "before_cursor_execute", fail)
        self.assertEqual(self.counts(), (0, 0, 0))
        with self.Session() as db:
            with patch.object(db, "commit", side_effect=RuntimeError("Synthetic commit failure")):
                with self.assertRaises(RuntimeError):
                    create_segment(self.teams[0], self.uploads[0], FilmSegmentCreate(**self.payload), db, SimpleNamespace(id=self.users[0]), None)
            self.assertFalse(db.in_transaction())
        self.assertEqual(self.counts(), (0, 0, 0))
        self.segment()

    def test_publish_rollback_and_postcommit_response_loss(self):
        segment_id = self.segment()
        key = FilmSegmentPublish(client_request_id=uuid4())
        with self.Session() as db:
            with patch.object(db, "commit", side_effect=RuntimeError("Synthetic failure")):
                with self.assertRaises(RuntimeError):
                    publish_segment_as_clip(self.teams[0], self.uploads[0], segment_id, db, SimpleNamespace(id=self.users[0]), None, key)
            self.assertFalse(db.in_transaction())
        self.assertEqual(self.counts(), (1, 0, 1))
        with patch("app.api.v1.routes.film.link_clip_to_possessions", side_effect=RuntimeError("Response lost")):
            self.assertEqual(self.client.post(self.publish_url(segment_id), json=key.model_dump(mode="json")).status_code, 500)
        self.assertEqual(self.client.post(self.publish_url(segment_id), json=key.model_dump(mode="json")).status_code, 201)
        self.assertEqual(self.counts(), (1, 1, 2))

    def race(self, publish=False, mismatch=False):
        segment_id = self.segment() if publish else None
        first_reserved, second_attempted = threading.Event(), threading.Event()

        def before(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO film_segment_request") and connection.info.get("writer") == "second":
                second_attempted.set()

        def after(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO film_segment_request") and connection.info.get("writer") == "first":
                first_reserved.set()
                self.assertTrue(second_attempted.wait(5))

        event.listen(self.engine, "before_cursor_execute", before)
        event.listen(self.engine, "after_cursor_execute", after)
        try:
            def write(writer):
                with self.Session() as db:
                    db.connection().info["writer"] = writer
                    try:
                        if publish:
                            result = publish_segment_as_clip(self.teams[0], self.uploads[0], segment_id, db, SimpleNamespace(id=self.users[0]), None, FilmSegmentPublish(client_request_id=self.payload["client_request_id"]))
                        else:
                            payload = {**self.payload, "notes": "Different" if mismatch and writer == "second" else None}
                            result = create_segment(self.teams[0], self.uploads[0], FilmSegmentCreate(**payload), db, SimpleNamespace(id=self.users[0]), None)
                        return 201, result.id
                    except HTTPException as error:
                        return error.status_code, None

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(write, "first")
                self.assertTrue(first_reserved.wait(5))
                second = pool.submit(write, "second")
                return first.result(15), second.result(15)
        finally:
            event.remove(self.engine, "before_cursor_execute", before)
            event.remove(self.engine, "after_cursor_execute", after)

    def test_concurrent_create_replay(self):
        first, second = self.race()
        self.assertEqual(first, second)
        self.assertEqual(first[0], 201)
        self.assertEqual(self.counts(), (1, 0, 1))

    def test_concurrent_create_mismatch(self):
        first, second = self.race(mismatch=True)
        self.assertEqual((first[0], second[0]), (201, 409))
        self.assertEqual(self.counts(), (1, 0, 1))

    def test_concurrent_publish_replay(self):
        first, second = self.race(publish=True)
        self.assertEqual(first, second)
        self.assertEqual(first[0], 201)
        self.assertEqual(self.counts(), (1, 1, 2))

    def test_local_migration_matches_model_and_downgrades(self):
        path = Path(__file__).resolve().parents[1] / "alembic/versions/0021_film_segment_requests.py"
        spec = importlib.util.spec_from_file_location("segment_migration", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual((migration.revision, migration.down_revision), ("0021", "0020"))
        with self.engine.begin() as connection:
            FilmSegmentRequest.__table__.drop(connection)
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
                schema = inspect(connection)
                model = FilmSegmentRequest.__table__
                self.assertEqual({column["name"] for column in schema.get_columns(model.name)}, set(model.columns.keys()))
                self.assertEqual(schema.get_pk_constraint(model.name)["constrained_columns"], [column.name for column in model.primary_key])
                self.assertEqual({tuple(item["column_names"]) for item in schema.get_unique_constraints(model.name)}, {("segment_id",), ("clip_id",)})
                self.assertEqual({(tuple(item["constrained_columns"]), item["options"].get("ondelete")) for item in schema.get_foreign_keys(model.name)}, {(("created_by_id",), "RESTRICT"), (("team_id",), "RESTRICT"), (("segment_id",), "SET NULL"), (("clip_id",), "SET NULL")})
                migration.downgrade()
                self.assertNotIn(model.name, inspect(connection).get_table_names())
