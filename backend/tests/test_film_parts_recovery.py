import os
import unittest
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from botocore.exceptions import ClientError, EndpointConnectionError
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import film
from app.core.security import create_access_token
from app.models import Base, GameUpload, Team, TeamMembership, User


class FilmPartsRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.mock(patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden")))
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()
        self.addCleanup(self.db.close)
        self.team = Team(name="Valley")
        self.other_team = Team(name="Other")
        self.user = User(email="coach@example.com", hashed_password="unused")
        self.outsider = User(email="outsider@example.com", hashed_password="unused")
        self.db.add_all([self.team, self.other_team, self.user, self.outsider])
        self.db.flush()
        self.db.add_all([
            TeamMembership(team_id=self.team.id, user_id=self.user.id),
            TeamMembership(team_id=self.other_team.id, user_id=self.user.id),
        ])
        self.upload = GameUpload(
            team_id=self.team.id, title="Game", storage_url="r2://aim-film/game.mp4",
            storage_upload_id="multipart-1", size_bytes=film.FILM_PART_BYTES + 10, status="uploading",
        )
        self.db.add(self.upload)
        self.db.commit()
        self.app = FastAPI()
        self.app.include_router(film.router, prefix="/api/v1")

        def get_db():
            with self.Session() as session:
                yield session

        self.app.dependency_overrides[deps.get_db_session] = get_db
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.headers = {"Authorization": f"Bearer {create_access_token(str(self.user.id))}"}
        self.url = f"/api/v1/teams/{self.team.id}/film/{self.upload.id}/upload/parts"
        self.parts = self.mock(patch.object(film.storage, "list_parts", side_effect=self.storage_error("NoSuchUpload")))
        self.head = self.mock(patch.object(film.storage, "object_size", return_value=self.upload.size_bytes))
        self.complete = self.mock(patch.object(film.storage, "complete_multipart_upload"))
        self.abort = self.mock(patch.object(film.storage, "abort_multipart_upload"))
        self.delete = self.mock(patch.object(film.storage, "delete_object"))
        self.process = self.mock(patch.object(film, "_process_upload_async"))
        self.capture = self.mock(patch.object(film.sentry_sdk, "capture_exception"))
        self.before = self.row_snapshot()
        self.writes = []
        event.listen(self.engine, "before_cursor_execute", self.record_write)

    def mock(self, patcher):
        mocked = patcher.start()
        self.addCleanup(patcher.stop)
        return mocked

    def storage_error(self, code, operation="ListParts"):
        return ClientError({"Error": {"Code": code, "Message": "private provider details"}}, operation)

    def record_write(self, connection, cursor, statement, parameters, context, executemany):
        if statement.lstrip().split()[0].upper() in {"INSERT", "UPDATE", "DELETE"}:
            self.writes.append(statement)

    def row_snapshot(self):
        self.db.expire_all()
        upload = self.db.get(GameUpload, self.upload.id)
        return {column.name: getattr(upload, column.name) for column in GameUpload.__table__.columns}

    def assert_read_only(self):
        self.assertEqual(self.row_snapshot(), self.before)
        self.assertEqual(self.writes, [])
        self.assertEqual(self.db.query(GameUpload).count(), 1)
        for operation in (self.complete, self.abort, self.delete, self.process):
            operation.assert_not_called()

    def test_exact_size_conflict_is_read_only(self):
        response = self.client.get(self.url, headers=self.headers)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(response.json(), {
            "detail": "Film bytes already received; complete the upload to reconcile its state.",
        })
        self.parts.assert_called_once_with("game.mp4", "multipart-1")
        self.head.assert_called_once_with("game.mp4")
        self.assert_read_only()

    def test_mismatched_size_conflict_is_read_only(self):
        for size in (0, self.upload.size_bytes - 1, self.upload.size_bytes + 1):
            with self.subTest(size=size):
                self.head.return_value = size
                response = self.client.get(self.url, headers=self.headers)
                self.assertEqual(response.status_code, 409, response.text)
                self.assertEqual(response.json(), {"detail": "The completed film size does not match this upload."})
                self.assert_read_only()

    def test_absent_or_failed_head_is_sanitized(self):
        errors = [self.storage_error(code, "HeadObject") for code in (
            "404", "NoSuchKey", "NotFound", "AccessDenied", "403", "InternalError", "SlowDown",
        )] + [EndpointConnectionError(endpoint_url="https://private.invalid"),
             film.storage.StorageNotConfigured("private configuration"), KeyError("ContentLength"),
             TypeError("invalid HEAD response"), ValueError("invalid HEAD response")]
        for error in errors:
            with self.subTest(error=error):
                self.head.side_effect = error
                response = self.client.get(self.url, headers=self.headers)
                self.assertEqual(response.status_code, 502, response.text)
                self.assertEqual(response.json(), {"detail": "Film storage is unavailable, try again"})
                self.assert_read_only()

    def test_ambiguous_head_sizes_are_not_recovery_signals(self):
        for size in (None, "67108874", True, -1, float(self.upload.size_bytes)):
            with self.subTest(size=size):
                self.head.return_value = size
                response = self.client.get(self.url, headers=self.headers)
                self.assertEqual(response.status_code, 502, response.text)
                self.assertEqual(response.json(), {"detail": "Film storage is unavailable, try again"})
                self.assert_read_only()

    def test_other_list_failures_do_not_head(self):
        errors = [self.storage_error(code) for code in (
            "AccessDenied", "403", "404", "NoSuchKey", "NotFound", "InternalError", "SlowDown",
        )] + [EndpointConnectionError(endpoint_url="https://private.invalid"),
             film.storage.StorageNotConfigured("private configuration")]
        for error in errors:
            with self.subTest(error=error):
                self.parts.side_effect = error
                response = self.client.get(self.url, headers=self.headers)
                self.assertEqual(response.status_code, 502, response.text)
                self.assertEqual(response.json(), {"detail": "Film storage is unavailable, try again"})
                self.head.assert_not_called()
                self.assert_read_only()

    def test_unknown_expected_size_is_not_a_recovery_signal(self):
        for size in (None, 0, -1):
            with self.subTest(size=size):
                self.upload.size_bytes = size
                self.db.commit()
                self.before = self.row_snapshot()
                self.writes.clear()
                response = self.client.get(self.url, headers=self.headers)
                self.assertEqual(response.status_code, 502, response.text)
                self.assertEqual(response.json(), {"detail": "Film storage is unavailable, try again"})
                self.assert_read_only()

    def test_normal_parts_are_unchanged(self):
        self.parts.side_effect = None
        for parts in ([], [{"part_number": 2, "size": 10, "etag": "private-etag"}]):
            with self.subTest(parts=parts):
                self.parts.return_value = parts
                response = self.client.get(self.url, headers=self.headers)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json(), [
                    {"part_number": part["part_number"], "size": part["size"]} for part in parts
                ])
                self.head.assert_not_called()
                self.assert_read_only()

    def test_terminal_and_non_multipart_rows_keep_existing_conflict(self):
        states = [(state, "multipart-1", "r2://aim-film/game.mp4") for state in (
            "processing", "ready", "error", "importing", "pending",
        )] + [("uploading", None, "r2://aim-film/game.mp4"), ("uploading", "multipart-1", "local.mp4")]
        for state, multipart_id, storage_url in states:
            with self.subTest(state=state, multipart_id=multipart_id, storage_url=storage_url):
                self.upload.status = state
                self.upload.storage_upload_id = multipart_id
                self.upload.storage_url = storage_url
                self.db.commit()
                self.before = self.row_snapshot()
                self.writes.clear()
                response = self.client.get(self.url, headers=self.headers)
                self.assertEqual(response.status_code, 409, response.text)
                self.assertEqual(response.json(), {"detail": "Upload is not in progress"})
                self.parts.assert_not_called()
                self.head.assert_not_called()
                self.assert_read_only()

    def test_auth_and_team_scoping_precede_storage(self):
        outsider_headers = {"Authorization": f"Bearer {create_access_token(str(self.outsider.id))}"}
        cases = (
            (self.url, {}, 401),
            (self.url, {"Authorization": "Bearer invalid"}, 403),
            (self.url, outsider_headers, 403),
            (self.url.replace(f"/teams/{self.team.id}/", f"/teams/{self.other_team.id}/"), self.headers, 404),
            (self.url.replace(f"/film/{self.upload.id}/", "/film/9999/"), self.headers, 404),
        )
        for url, headers, expected_status in cases:
            with self.subTest(url=url, expected_status=expected_status):
                response = self.client.get(url, headers=headers)
                self.assertEqual(response.status_code, expected_status, response.text)
                self.parts.assert_not_called()
                self.head.assert_not_called()
                self.assert_read_only()

    def test_conflict_then_existing_complete_reconciles_once(self):
        response = self.client.get(self.url, headers=self.headers)
        self.assertEqual(response.status_code, 409, response.text)
        self.assert_read_only()
        complete_url = self.url.removesuffix("parts") + "complete"
        response = self.client.post(complete_url, headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "processing")
        self.assertNotIn("storage_upload_id", response.json())
        self.assertEqual(self.row_snapshot()["status"], "processing")
        self.assertIsNone(self.row_snapshot()["storage_upload_id"])
        self.process.assert_called_once_with(self.upload.id)
        self.complete.assert_not_called()
        self.abort.assert_not_called()
        self.delete.assert_not_called()
        self.assertEqual(self.parts.call_count, 2)
        self.assertEqual(self.head.call_count, 2)
        retry = self.client.post(complete_url, headers=self.headers)
        self.assertEqual(retry.status_code, 200, retry.text)
        self.assertEqual(self.parts.call_count, 2)
        self.assertEqual(self.head.call_count, 2)
        self.process.assert_called_once_with(self.upload.id)
