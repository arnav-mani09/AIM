import os
import unittest
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, update
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import film
from app.models import Base, GameUpload, Team


class FilmUploadAbortTest(unittest.TestCase):
    def setUp(self):
        self.mock(patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden")))
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, expire_on_commit=False)()
        self.addCleanup(self.db.close)
        team = Team(name="Valley")
        self.db.add(team)
        self.db.flush()
        self.upload = GameUpload(
            team_id=team.id, title="Game", storage_url="r2://aim-film/game.mp4",
            storage_upload_id="multipart-1", size_bytes=10, status="uploading",
        )
        self.db.add(self.upload)
        self.db.commit()
        self.upload_id = self.upload.id
        app = FastAPI()
        app.include_router(film.router, prefix="/api/v1")
        app.dependency_overrides[deps.get_db_session] = lambda: self.db
        app.dependency_overrides[deps.require_team_membership] = lambda: object()
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.url = f"/api/v1/teams/{team.id}/film/{self.upload_id}/upload"
        self.abort = self.mock(patch.object(film.storage, "abort_multipart_upload"))
        self.head = self.mock(patch.object(film.storage, "object_size", return_value=10))
        self.delete_object = self.mock(patch.object(film.storage, "delete_object"))
        self.process = self.mock(patch.object(film, "_process_upload_async"))

    def tearDown(self):
        self.delete_object.assert_not_called()
        self.process.assert_not_called()

    def mock(self, patcher):
        mocked = patcher.start()
        self.addCleanup(patcher.stop)
        return mocked

    def missing_multipart(self):
        return ClientError({"Error": {"Code": "NoSuchUpload"}}, "AbortMultipartUpload")

    def assert_preserved(self):
        self.db.expire_all()
        upload = self.db.get(GameUpload, self.upload_id)
        self.assertIsNotNone(upload)
        self.assertEqual(upload.status, "uploading")
        self.assertEqual(upload.storage_upload_id, "multipart-1")

    def test_abort_removes_upload_and_lost_response_retry_is_specific_404(self):
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 204, response.text)
        self.assertEqual(response.content, b"")
        self.abort.assert_called_once_with("game.mp4", "multipart-1")
        self.head.assert_not_called()
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Upload not found"})

    def test_stale_uploading_instance_reloads_completed_state_before_abort(self):
        for upload_status in ("processing", "ready", "error"):
            with self.subTest(status=upload_status):
                self.db.execute(
                    update(GameUpload).where(GameUpload.id == self.upload_id)
                    .values(status=upload_status, storage_upload_id=None)
                    .execution_options(synchronize_session=False)
                )
                self.db.commit()
                self.assertEqual(self.upload.status, "uploading")
                response = self.client.delete(self.url)
                self.assertEqual(response.status_code, 409, response.text)
                self.assertEqual(response.json(), {"detail": "Upload is not in progress"})
                self.abort.assert_not_called()
                self.assertEqual(self.upload.status, upload_status)
                self.upload.status = "uploading"
                self.upload.storage_upload_id = "multipart-1"
                self.db.commit()

    def test_abort_select_compiles_with_postgresql_row_lock(self):
        queries = []
        query = self.db.query(GameUpload)
        original_first = query.__class__.first

        def record_first(current_query):
            queries.append(current_query)
            return original_first(current_query)

        with patch.object(query.__class__, "first", record_first):
            self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertTrue(queries)
        self.assertTrue(queries[0].load_options._populate_existing)
        statement = str(queries[0].statement.compile(dialect=postgresql.dialect()))
        self.assertIn("FOR UPDATE", statement)
        self.assertIn("game_upload.team_id =", statement)

    def test_stale_session_identifiers_are_refreshed_before_storage_abort(self):
        self.db.execute(
            update(GameUpload).where(GameUpload.id == self.upload_id)
            .values(storage_url="r2://aim-film/current.mp4", storage_upload_id="multipart-current")
            .execution_options(synchronize_session=False)
        )
        self.db.commit()
        self.assertEqual(self.upload.storage_upload_id, "multipart-1")
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.abort.assert_called_once_with("current.mp4", "multipart-current")

    def test_missing_session_and_missing_object_allow_cleanup(self):
        for code in ("404", "NoSuchKey", "NotFound"):
            with self.subTest(code=code):
                self.abort.side_effect = self.missing_multipart()
                self.head.side_effect = ClientError({"Error": {"Code": code}}, "HeadObject")
                with patch.object(self.db, "commit", side_effect=SQLAlchemyError("rollback")):
                    response = self.client.delete(self.url)
                self.assertEqual(response.status_code, 503, response.text)
                self.assert_preserved()
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertIsNone(self.db.get(GameUpload, self.upload_id))

    def test_missing_session_with_any_existing_object_refuses_abort(self):
        self.abort.side_effect = self.missing_multipart()
        for size in (0, 9, 10, 11):
            with self.subTest(size=size):
                self.head.return_value = size
                response = self.client.delete(self.url)
                self.assertEqual(response.status_code, 409, response.text)
                self.assertEqual(response.json(), {
                    "detail": "Film object already exists; complete the upload to reconcile its state."
                })
                self.assert_preserved()

    def test_existing_completed_object_remains_available_for_complete_reconciliation(self):
        self.abort.side_effect = self.missing_multipart()
        self.assertEqual(self.client.delete(self.url).status_code, 409)
        self.assert_preserved()
        tasks = BackgroundTasks()
        with patch.object(film.storage, "list_parts", side_effect=self.missing_multipart()):
            upload = film.complete_film_upload(self.upload.team_id, self.upload_id, tasks, self.db, object())
        self.assertEqual(upload.status, "processing")
        self.assertIsNone(upload.storage_upload_id)
        self.assertEqual(len(tasks.tasks), 1)
        self.assertEqual(self.client.delete(self.url).status_code, 409)
        self.assertEqual(self.abort.call_count, 1)

    def test_missing_session_with_ambiguous_head_failure_preserves_row(self):
        self.abort.side_effect = self.missing_multipart()
        for failure in (
            ClientError({"Error": {"Code": "AccessDenied"}}, "HeadObject"),
            ClientError({"Error": {"Code": "NoSuchBucket"}}, "HeadObject"),
            BotoCoreError(), film.storage.StorageNotConfigured("missing config"),
        ):
            with self.subTest(failure=failure):
                self.head.side_effect = failure
                response = self.client.delete(self.url)
                self.assertEqual(response.status_code, 502, response.text)
                self.assertEqual(response.json(), {"detail": "Film storage is unavailable, try again"})
                self.assert_preserved()

    def test_storage_failures_preserve_row_without_head_recovery(self):
        for failure in (
            ClientError({"Error": {"Code": "AccessDenied"}}, "AbortMultipartUpload"),
            BotoCoreError(), film.storage.StorageNotConfigured("missing config"),
        ):
            with self.subTest(failure=failure):
                self.abort.side_effect = failure
                response = self.client.delete(self.url)
                self.assertEqual(response.status_code, 502, response.text)
                self.assert_preserved()
        self.head.assert_not_called()

    def test_storage_success_database_rollback_then_retry_cleans_missing_session(self):
        self.abort.side_effect = [None, self.missing_multipart()]
        self.head.side_effect = ClientError({"Error": {"Code": "404"}}, "HeadObject")

        def fail_commit():
            self.db.flush()
            raise SQLAlchemyError("commit failed")

        with patch.object(self.db, "commit", side_effect=fail_commit):
            response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.json(), {"detail": "Film upload cancellation could not be saved, try again"})
        self.assert_preserved()
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertIsNone(self.db.get(GameUpload, self.upload_id))
        self.head.assert_called_once_with("game.mp4")

    def test_database_failure_retry_does_not_delete_a_completed_object(self):
        self.abort.side_effect = [None, self.missing_multipart()]
        with patch.object(self.db, "commit", side_effect=SQLAlchemyError("commit failed")):
            self.assertEqual(self.client.delete(self.url).status_code, 503)
        self.assert_preserved()
        self.assertEqual(self.client.delete(self.url).status_code, 409)
        self.assert_preserved()

    def test_database_delete_failure_rolls_back(self):
        with patch.object(self.db, "delete", side_effect=SQLAlchemyError("delete failed")):
            response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 503, response.text)
        self.assert_preserved()

    def test_non_uploading_or_invalid_session_is_conflict(self):
        for values in (
            {"status": "processing"}, {"status": "ready"}, {"status": "error"},
            {"status": "pending"}, {"status": "importing"},
            {"storage_upload_id": None}, {"storage_url": "local.mp4"},
        ):
            with self.subTest(values=values):
                for field, value in values.items():
                    setattr(self.upload, field, value)
                self.db.commit()
                self.assertEqual(self.client.delete(self.url).status_code, 409)
                self.upload.status = "uploading"
                self.upload.storage_upload_id = "multipart-1"
                self.upload.storage_url = "r2://aim-film/game.mp4"
                self.db.commit()
        self.abort.assert_not_called()
        self.head.assert_not_called()

    def test_missing_and_cross_team_uploads_are_specific_404(self):
        for url in (
            self.url.replace(f"/film/{self.upload_id}/", "/film/9999/"),
            self.url.replace(f"/teams/{self.upload.team_id}/", "/teams/9999/"),
        ):
            response = self.client.delete(url)
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json(), {"detail": "Upload not found"})
        self.abort.assert_not_called()
