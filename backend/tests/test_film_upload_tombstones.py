import os
import importlib.util
import io
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.config import Config
from alembic.script import ScriptDirectory
from botocore.exceptions import ClientError
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import Column, ForeignKey, Integer, MetaData, Table, create_engine, event, inspect, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import film
from app.models import Base, FilmUploadRequest, GameUpload, Team, User
from app.schemas.game_upload import FilmUploadStart


TOMBSTONE_DETAIL = "This film upload request was cancelled or deleted. Start a new upload to send this film again."


class FilmUploadTombstoneTest(unittest.TestCase):
    def setUp(self):
        self.mock(patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden")))
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)

        @event.listens_for(self.engine, "connect")
        def enable_foreign_keys(connection, connection_record):
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False)
        with self.Session() as db:
            team = Team(name="Valley")
            user = User(email="tombstone@example.com", hashed_password="x")
            db.add_all([team, user])
            db.commit()
            self.team_id, self.user_id = team.id, user.id
        self.app = FastAPI()
        self.app.include_router(film.router, prefix="/api/v1")

        def get_db():
            with self.Session() as db:
                yield db

        self.app.dependency_overrides[deps.get_db_session] = get_db
        self.app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.user_id)
        self.app.dependency_overrides[deps.require_team_membership] = lambda: True
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.base_url = f"/api/v1/teams/{self.team_id}/film"
        self.payload = dict(title="Game", filename="game.mp4", content_type="video/mp4",
                            size_bytes=10, client_request_id=str(uuid4()))
        self.create = self.mock(patch.object(film.storage, "create_multipart_upload", return_value="multipart-1"))
        self.abort = self.mock(patch.object(film.storage, "abort_multipart_upload"))
        self.delete = self.mock(patch.object(film.storage, "delete_object"))
        self.cancel = self.mock(patch.object(film.FilmProcessingService, "cancel_job"))
        self.dispatch = self.mock(patch.object(film, "_process_upload_async"))

    def mock(self, patcher):
        mocked = patcher.start()
        self.addCleanup(patcher.stop)
        return mocked

    def start(self, payload=None):
        return self.client.post(f"{self.base_url}/uploads", json=payload or self.payload)

    def create_upload(self):
        response = self.start()
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["upload"]["id"]

    def remove(self, upload_id, abort):
        suffix = "/upload" if abort else ""
        return self.client.delete(f"{self.base_url}/{upload_id}{suffix}")

    def assert_tombstone(self):
        calls = (self.create.call_count, self.abort.call_count, self.delete.call_count, self.cancel.call_count)
        response = self.start()
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json(), {"detail": TOMBSTONE_DETAIL})
        self.assertEqual(calls, (self.create.call_count, self.abort.call_count, self.delete.call_count,
                                 self.cancel.call_count))
        self.dispatch.assert_not_called()
        with self.Session() as db:
            self.assertEqual(db.query(GameUpload).count(), 0)

    def test_same_key_after_abort_does_not_recreate_upload(self):
        upload_id = self.create_upload()
        self.assertEqual(self.remove(upload_id, abort=True).status_code, 204)
        self.assert_tombstone()

    def test_same_key_after_ready_film_deletion_does_not_recreate_upload(self):
        upload_id = self.create_upload()
        with self.Session() as db:
            upload = db.get(GameUpload, upload_id)
            upload.status = "ready"
            upload.storage_upload_id = None
            db.commit()
        self.assertEqual(self.remove(upload_id, abort=False).status_code, 204)
        self.assert_tombstone()

    def forget_binding(self):
        with self.Session() as db:
            db.query(FilmUploadRequest).delete()
            db.commit()

    def test_pre_schema_keyed_rows_are_tombstoned_by_both_delete_paths(self):
        for abort in (True, False):
            with self.subTest(abort=abort):
                self.payload["client_request_id"] = str(uuid4())
                upload_id = self.create_upload()
                self.forget_binding()
                self.assertEqual(self.remove(upload_id, abort).status_code, 204)
                self.assert_tombstone()
                with self.Session() as db:
                    record = db.query(FilmUploadRequest).one()
                    self.assertEqual(record.client_request_id, self.payload["client_request_id"])
                    self.assertIsNone(record.upload_id)

    def test_live_legacy_replay_lazily_commits_binding_and_keeps_current_state(self):
        upload_id = self.create_upload()
        self.forget_binding()
        with self.Session() as db:
            upload = db.get(GameUpload, upload_id)
            upload.status = "ready"
            upload.storage_upload_id = None
            db.commit()
        response = self.start()
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["upload"]["id"], upload_id)
        self.assertEqual(response.json()["upload"]["status"], "ready")
        with self.Session() as db:
            self.assertEqual(db.query(FilmUploadRequest).one().upload_id, upload_id)
        self.create.assert_called_once()
        self.assertEqual(self.remove(upload_id, False).status_code, 204)
        self.assert_tombstone()

    def test_conflicting_fingerprint_remains_different_film_conflict(self):
        upload_id = self.create_upload()
        self.assertEqual(self.remove(upload_id, True).status_code, 204)
        response = self.start({**self.payload, "notes": "different"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {"detail": "client_request_id was already used for a different film upload"})
        self.create.assert_called_once()
        self.assert_tombstone()

    def test_new_key_is_independent_after_tombstone(self):
        upload_id = self.create_upload()
        self.assertEqual(self.remove(upload_id, True).status_code, 204)
        self.assert_tombstone()
        self.payload["client_request_id"] = str(uuid4())
        next_id = self.create_upload()
        response = self.start()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["upload"]["id"], next_id)
        self.assertEqual(self.create.call_count, 2)
        with self.Session() as db:
            self.assertEqual(db.query(FilmUploadRequest).count(), 2)

    def test_tombstones_are_scoped_to_authenticated_uploader_and_team(self):
        upload_id = self.create_upload()
        self.assertEqual(self.remove(upload_id, True).status_code, 204)
        original_user = self.user_id
        with self.Session() as db:
            other_user = User(email="other@example.com", hashed_password="x")
            other_team = Team(name="Other")
            db.add_all([other_user, other_team])
            db.commit()
            other_user_id, other_team_id = other_user.id, other_team.id
        self.user_id = other_user_id
        self.create_upload()
        self.user_id = original_user
        self.base_url = f"/api/v1/teams/{other_team_id}/film"
        self.create_upload()
        self.assertEqual(self.create.call_count, 3)
        with self.Session() as db:
            self.assertEqual(db.query(FilmUploadRequest).count(), 3)

    def test_membership_and_cross_team_checks_precede_tombstone_changes(self):
        upload_id = self.create_upload()

        def forbidden():
            raise HTTPException(403, "Not a team member")

        self.app.dependency_overrides[deps.require_team_membership] = forbidden
        self.assertEqual(self.remove(upload_id, True).status_code, 403)
        self.assertEqual(self.remove(upload_id, False).status_code, 403)
        self.assertEqual(self.start().status_code, 403)
        self.app.dependency_overrides[deps.require_team_membership] = lambda: True
        with self.Session() as db:
            other_team = Team(name="Other")
            db.add(other_team)
            db.commit()
            other_team_id = other_team.id
        for suffix in ("", "/upload"):
            response = self.client.delete(f"/api/v1/teams/{other_team_id}/film/{upload_id}{suffix}")
            self.assertEqual(response.status_code, 404)
        with self.Session() as db:
            self.assertEqual(db.query(FilmUploadRequest).one().upload_id, upload_id)
        self.abort.assert_not_called()
        self.delete.assert_not_called()
        self.create.assert_called_once()

    def test_existing_binding_survives_loss_of_json_metadata(self):
        upload_id = self.create_upload()
        with self.Session() as db:
            db.get(GameUpload, upload_id).events_info = None
            db.commit()
        self.assertEqual(self.start().status_code, 201)
        self.assertEqual(self.remove(upload_id, True).status_code, 204)
        self.assert_tombstone()

    def test_authorized_member_deletion_tombstones_original_uploader_scope(self):
        upload_id = self.create_upload()
        original_user = self.user_id
        with self.Session() as db:
            member = User(email="member@example.com", hashed_password="x")
            db.add(member)
            db.commit()
            self.user_id = member.id
        self.assertEqual(self.remove(upload_id, True).status_code, 204)
        self.user_id = original_user
        self.assert_tombstone()

    def test_database_upload_deletion_sets_tombstone_even_with_id_reuse(self):
        upload_id = self.create_upload()
        with self.Session() as db:
            db.query(GameUpload).filter_by(id=upload_id).delete()
            db.commit()
            self.assertIsNone(db.query(FilmUploadRequest).one().upload_id)
        self.assert_tombstone()
        with self.Session() as db:
            db.add(GameUpload(id=upload_id, team_id=self.team_id, uploaded_by_id=self.user_id,
                              title="Independent", storage_url="r2://aim-film/other.mp4", status="ready"))
            db.commit()
        response = self.start()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {"detail": TOMBSTONE_DETAIL})
        self.create.assert_called_once()

    def test_malformed_old_metadata_does_not_fabricate_identity(self):
        for info in ({"id": str(uuid4())}, {"id": "not-a-uuid", "sha256": "a" * 64}):
            upload_id = self.create_upload()
            self.forget_binding()
            with self.Session() as db:
                db.get(GameUpload, upload_id).events_info = {"film_upload_request": info}
                db.commit()
            self.assertEqual(self.remove(upload_id, True).status_code, 204)
            with self.Session() as db:
                self.assertEqual(db.query(FilmUploadRequest).count(), 0)
            self.payload["client_request_id"] = str(uuid4())

    def test_keyless_and_older_unkeyed_uploads_do_not_get_fabricated_identity(self):
        for abort in (True, False):
            self.payload.pop("client_request_id", None)
            upload_id = self.create_upload()
            self.assertEqual(self.remove(upload_id, abort).status_code, 204)
        with self.Session() as db:
            self.assertEqual(db.query(FilmUploadRequest).count(), 0)
        self.assertEqual(self.create.call_count, 2)

    def test_non_mapping_legacy_metadata_does_not_block_deletion(self):
        self.payload.pop("client_request_id", None)
        for abort in (True, False):
            for metadata in (["legacy"], "legacy", 1):
                with self.subTest(abort=abort, metadata=metadata):
                    upload_id = self.create_upload()
                    with self.Session() as db:
                        db.get(GameUpload, upload_id).events_info = metadata
                        db.commit()
                    self.assertEqual(self.remove(upload_id, abort).status_code, 204)
                    with self.Session() as db:
                        self.assertEqual(db.query(FilmUploadRequest).count(), 0)

    def test_deletion_commit_failure_rolls_back_existing_and_legacy_records(self):
        for abort in (True, False):
            for legacy in (True, False):
                with self.subTest(abort=abort, legacy=legacy):
                    upload_id = self.create_upload()
                    if legacy:
                        self.forget_binding()
                    with self.Session() as db:
                        with patch.object(db, "commit", side_effect=SQLAlchemyError("commit failed")):
                            if abort:
                                with self.assertRaises(HTTPException) as caught:
                                    film.abort_film_upload(self.team_id, upload_id, db, True)
                                self.assertEqual(caught.exception.status_code, 503)
                            else:
                                with self.assertRaises(SQLAlchemyError):
                                    film.delete_game_film(self.team_id, upload_id, db, True)
                                db.rollback()
                    with self.Session() as db:
                        self.assertIsNotNone(db.get(GameUpload, upload_id))
                        record = db.query(FilmUploadRequest).filter_by(
                            client_request_id=self.payload["client_request_id"],
                        ).first()
                        if legacy:
                            self.assertIsNone(record)
                        else:
                            self.assertEqual(record.upload_id, upload_id)
                    self.assertEqual(self.start().status_code, 201)
                    self.assertEqual(self.remove(upload_id, abort).status_code, 204)
                    self.assert_tombstone()
                    self.payload["client_request_id"] = str(uuid4())

    def test_storage_failure_does_not_commit_tombstone(self):
        for abort in (True, False):
            upload_id = self.create_upload()
            provider = self.abort if abort else self.delete
            if not abort:
                with self.Session() as db:
                    upload = db.get(GameUpload, upload_id)
                    upload.status = "ready"
                    upload.storage_upload_id = None
                    db.commit()
            provider.side_effect = ClientError({"Error": {"Code": "AccessDenied"}}, "DeleteObject")
            self.assertEqual(self.remove(upload_id, abort).status_code, 502)
            provider.side_effect = None
            with self.Session() as db:
                self.assertEqual(db.query(FilmUploadRequest).filter_by(
                    client_request_id=self.payload["client_request_id"],
                ).one().upload_id, upload_id)
            self.assertEqual(self.start().status_code, 201)
            self.assertEqual(self.remove(upload_id, abort).status_code, 204)
            self.payload["client_request_id"] = str(uuid4())

    def test_creation_commit_failure_rolls_back_record_and_upload(self):
        with patch("sqlalchemy.orm.Session.commit", side_effect=SQLAlchemyError("commit failed")):
            with self.assertRaises(SQLAlchemyError):
                self.start()
        with self.Session() as db:
            self.assertEqual(db.query(FilmUploadRequest).count(), 0)
            self.assertEqual(db.query(GameUpload).count(), 0)
        self.create_upload()
        self.assertEqual(self.create.call_count, 2)

    def test_lazy_binding_commit_failure_leaves_legacy_upload_replayable(self):
        upload_id = self.create_upload()
        self.forget_binding()
        with patch("sqlalchemy.orm.Session.commit", side_effect=SQLAlchemyError("commit failed")):
            with self.assertRaises(SQLAlchemyError):
                self.start()
        with self.Session() as db:
            self.assertEqual(db.query(FilmUploadRequest).count(), 0)
            self.assertIsNotNone(db.get(GameUpload, upload_id))
        self.assertEqual(self.start().status_code, 201)
        self.assertEqual(self.remove(upload_id, True).status_code, 204)
        self.assert_tombstone()
        self.create.assert_called_once()


class FilmUploadTombstoneMigrationTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        self.connection = self.engine.connect()
        self.addCleanup(self.connection.close)
        self.connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        self.metadata = MetaData()
        Table("team", self.metadata, Column("id", Integer, primary_key=True))
        Table("user", self.metadata, Column("id", Integer, primary_key=True))
        Table("game_upload", self.metadata, Column("id", Integer, primary_key=True),
              Column("team_id", Integer, ForeignKey("team.id")))
        self.metadata.create_all(self.connection)
        for table in ("team", "user", "game_upload"):
            self.connection.execute(self.metadata.tables[table].insert().values(id=1))
        path = Path(__file__).resolve().parents[1] / "alembic/versions/0017_film_upload_requests.py"
        spec = importlib.util.spec_from_file_location("tombstone_migration", path)
        self.migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.migration)
        self.operations = Operations(MigrationContext.configure(self.connection))

    def upgrade(self):
        with patch.object(self.migration, "op", self.operations):
            self.migration.upgrade()
        self.requests = Table("film_upload_request", MetaData(), autoload_with=self.connection)

    def test_local_upgrade_downgrade_no_backfill_and_model_shape(self):
        self.upgrade()
        self.assertEqual(self.connection.execute(select(self.requests)).all(), [])
        self.assertEqual(set(self.requests.columns.keys()), set(FilmUploadRequest.__table__.columns.keys()))
        self.assertEqual(list(self.requests.primary_key.columns.keys()),
                         ["team_id", "uploaded_by_id", "client_request_id"])
        with patch.object(self.migration, "op", self.operations):
            self.migration.downgrade()
        self.assertNotIn("film_upload_request", inspect(self.connection).get_table_names())
        self.assertEqual(self.connection.execute(select(self.metadata.tables["game_upload"].c.id)).scalar_one(), 1)

    def test_unique_scope_nullable_upload_and_fk_tombstone_retention(self):
        self.upgrade()
        values = dict(team_id=1, uploaded_by_id=1, client_request_id=str(uuid4()),
                      fingerprint="a" * 64, upload_id=1)
        self.connection.execute(self.requests.insert().values(**values))
        with self.assertRaises(IntegrityError), self.connection.begin_nested():
            self.connection.execute(self.requests.insert().values(**values))
        with self.assertRaises(IntegrityError), self.connection.begin_nested():
            self.connection.execute(self.requests.insert().values(**{**values, "client_request_id": str(uuid4())}))
        self.connection.execute(self.metadata.tables["game_upload"].delete())
        self.assertIsNone(self.connection.execute(select(self.requests.c.upload_id)).scalar_one())
        self.connection.execute(self.requests.insert().values(**{**values, "client_request_id": str(uuid4()),
                                                               "upload_id": None}))
        for table in ("team", "user"):
            with self.assertRaises(IntegrityError), self.connection.begin_nested():
                self.connection.execute(self.metadata.tables[table].delete())
        self.assertEqual(len(self.connection.execute(select(self.requests)).all()), 2)

    def test_local_alembic_head_and_postgres_ddl_without_connection(self):
        config = Config()
        config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
        self.assertEqual(ScriptDirectory.from_config(config).get_heads(), ["0018"])
        self.assertEqual(self.migration.down_revision, "0016")
        output = io.StringIO()
        operations = Operations(MigrationContext.configure(dialect_name="postgresql", opts={
            "as_sql": True, "output_buffer": output,
        }))
        with patch.object(self.migration, "op", operations):
            self.migration.upgrade()
        self.assertIn("ON DELETE SET NULL", output.getvalue())
        self.assertIn("PRIMARY KEY (team_id, uploaded_by_id, client_request_id)", output.getvalue())


class FilmUploadTombstoneConcurrencyTest(unittest.TestCase):
    def test_delete_serializes_before_late_replay_on_separate_sessions(self):
        self.check_order(replay_first=False)

    def test_live_replay_serializes_before_deletion_on_separate_sessions(self):
        self.check_order(replay_first=True)

    def check_order(self, replay_first):
        with patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden")):
            for abort in (True, False):
                for legacy in (True, False):
                    with self.subTest(abort=abort, legacy=legacy), tempfile.TemporaryDirectory() as directory:
                        engine = create_engine(f"sqlite:///{directory}/replay.db", connect_args={"timeout": 5})
                        try:
                            self.run_contenders(engine, abort, legacy, replay_first)
                        finally:
                            engine.dispose()

    def run_contenders(self, engine, abort, legacy, replay_first):
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine, autoflush=False)
        with Session() as db:
            team = Team(name="Valley")
            user = User(email="concurrency@example.com", hashed_password="x")
            db.add_all([team, user])
            db.commit()
            team_id, user_id = team.id, user.id
        payload = FilmUploadStart(title="Game", filename="game.mp4", content_type="video/mp4",
                                  size_bytes=10, client_request_id=uuid4())
        with Session() as db, patch.object(film.storage, "create_multipart_upload", return_value="multipart-1"):
            upload_id = film.start_film_upload(team_id, payload, db, SimpleNamespace(id=user_id), True).upload.id
        with Session() as db:
            if legacy:
                db.query(FilmUploadRequest).delete()
            if not abort:
                upload = db.get(GameUpload, upload_id)
                upload.status = "ready"
                upload.storage_upload_id = None
            db.commit()
        provider_entered = threading.Event()
        contender_attempted = threading.Event()

        def observe_update(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("UPDATE team SET name=team.name") and provider_entered.is_set():
                contender_attempted.set()
            if replay_first and statement.startswith("SELECT film_upload_request.") and not provider_entered.is_set():
                provider_entered.set()
                self.assertTrue(contender_attempted.wait(5), "Deletion did not attempt team lock")

        def hold_delete(*args):
            provider_entered.set()
            self.assertTrue(contender_attempted.wait(5), "Replay did not attempt team lock")

        def delete_upload():
            with Session() as db:
                handler = film.abort_film_upload if abort else film.delete_game_film
                handler(team_id, upload_id, db, True)

        def replay_upload():
            with Session() as db:
                db.query(Team).filter_by(id=team_id).one()
                try:
                    result = film.start_film_upload(team_id, payload, db, SimpleNamespace(id=user_id), True)
                except HTTPException as exc:
                    return exc.status_code, exc.detail
                return 201, result.upload.id

        event.listen(engine, "before_cursor_execute", observe_update)
        provider_name = "abort_multipart_upload" if abort else "delete_object"
        try:
            with patch.object(film.storage, provider_name, side_effect=None if replay_first else hold_delete), patch.object(
                film.storage, "create_multipart_upload", side_effect=AssertionError("Replay reached storage"),
            ), patch.object(film, "_process_upload_async") as dispatch:
                with ThreadPoolExecutor(max_workers=2) as executor:
                    if replay_first:
                        replay = executor.submit(replay_upload)
                        self.assertTrue(provider_entered.wait(5), "Replay did not reach identity lookup")
                        deletion = executor.submit(delete_upload)
                    else:
                        deletion = executor.submit(delete_upload)
                        self.assertTrue(provider_entered.wait(5), "Deletion did not reach storage")
                        replay = executor.submit(replay_upload)
                    deletion.result(timeout=10)
                    expected = (201, upload_id) if replay_first else (409, TOMBSTONE_DETAIL)
                    self.assertEqual(replay.result(timeout=10), expected)
                dispatch.assert_not_called()
        finally:
            event.remove(engine, "before_cursor_execute", observe_update)
        with Session() as db:
            self.assertEqual(db.query(GameUpload).count(), 0)
            self.assertIsNone(db.query(FilmUploadRequest).one().upload_id)
