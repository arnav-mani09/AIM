import os
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import film
from app.core.security import create_access_token
from app.models import Base, Clip, FilmSegment, GameUpload, ShotEvent, Team, TeamMembership, User
from app.services.film_processing import FilmProcessingService, ORPHANED_PROCESSING_ERROR, STUCK_AFTER


class ProcessingRetryTest(unittest.TestCase):
    def setUp(self):
        blocker = patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden"))
        blocker.start()
        self.addCleanup(blocker.stop)
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()
        self.addCleanup(self.db.close)
        team = Team(name="Team")
        other = Team(name="Other")
        user = User(email="retry@example.com", hashed_password="unused")
        outsider = User(email="outsider@example.com", hashed_password="unused")
        self.db.add_all([team, other, user, outsider])
        self.db.flush()
        self.db.add_all([TeamMembership(team_id=team.id, user_id=user.id),
                         TeamMembership(team_id=other.id, user_id=user.id)])
        self.upload = GameUpload(team_id=team.id, title="Film", status="error",
                                 storage_url="r2://aim-film/game.mp4", duration_seconds=100,
                                 proxy_url="r2://aim-film/proxy.mp4", tracks_url="r2://aim-film/tracks.json",
                                 events_info={"teams_swapped": True}, events_status="done",
                                 processing_error="Please retry processing.", processing_attempts=2)
        self.db.add(self.upload)
        self.db.flush()
        self.db.add_all([FilmSegment(upload_id=self.upload.id, start_second=1, end_second=10, label="Keep"),
                         Clip(team_id=team.id, source_upload_id=self.upload.id, title="Keep clip",
                              storage_url="r2://aim-film/clip.mp4"),
                         ShotEvent(upload_id=self.upload.id, t=5, team="valley", shot_type="fg2",
                                   made=True, confidence=1, status="confirmed")])
        self.db.commit()
        self.url = f"/api/v1/teams/{team.id}/film/{self.upload.id}/processing/retry"
        self.other_url = f"/api/v1/teams/{other.id}/film/{self.upload.id}/processing/retry"
        self.read_url = self.url.removesuffix("/processing/retry")
        self.headers = {"Authorization": f"Bearer {create_access_token(str(user.id))}"}
        self.outsider_headers = {"Authorization": f"Bearer {create_access_token(str(outsider.id))}"}
        app = FastAPI()
        app.include_router(film.router, prefix="/api/v1")

        def get_db():
            with self.Session() as session:
                yield session

        app.dependency_overrides[deps.get_db_session] = get_db
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        dispatch = patch.object(film, "_process_upload_async")
        self.dispatch = dispatch.start()
        self.addCleanup(dispatch.stop)

    def post(self):
        return self.client.post(self.url, headers=self.headers)

    def test_membership_and_team_scope(self):
        self.assertEqual(self.client.post(self.url).status_code, 401)
        self.assertEqual(self.client.post(self.url, headers=self.outsider_headers).status_code, 403)
        self.assertEqual(self.client.post(self.other_url, headers=self.headers).status_code, 404)
        self.dispatch.assert_not_called()

    def test_invalid_and_unfinished_states(self):
        for changes in ({"status": "uploading"}, {"status": "importing"}, {"status": "pending"},
                        {"storage_upload_id": "multipart"}, {"import_job_id": "import"},
                        {"import_started_at": datetime.utcnow()},
                        {"storage_url": "https://invalid.example/film.mp4"},
                        {"storage_url": "r2://wrong-bucket/film.mp4"},
                        {"storage_url": "r2://aim-film/"}, {"processing_job_id": "worker"}):
            with self.subTest(changes=changes):
                previous = {name: getattr(self.upload, name) for name in changes}
                for name, value in changes.items():
                    setattr(self.upload, name, value)
                self.db.commit()
                self.assertEqual(self.post().status_code, 409)
                for name, value in previous.items():
                    setattr(self.upload, name, value)
                self.db.commit()
        self.dispatch.assert_not_called()

    def test_retry_is_durable_idempotent_and_preserves_results(self):
        def check_commit(upload_id):
            with self.Session() as session:
                self.assertEqual(session.get(GameUpload, upload_id).status, "processing")

        self.dispatch.side_effect = check_commit
        before = {column.name: getattr(self.upload, column.name) for column in GameUpload.__table__.columns}
        response = self.post()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "processing")
        self.assertEqual(self.post().status_code, 200)
        self.dispatch.assert_called_once_with(self.upload.id)
        self.db.refresh(self.upload)
        for name, value in before.items():
            if name not in {"status", "processing_error", "processing_started_at", "processing_attempts"}:
                self.assertEqual(getattr(self.upload, name), value, name)
        self.assertEqual(self.db.query(FilmSegment).one().label, "Keep")
        self.assertEqual(self.db.query(Clip).one().title, "Keep clip")
        self.assertEqual(self.db.query(ShotEvent).one().status, "confirmed")
        self.assertTrue(self.db.query(ShotEvent).one().made)
        self.upload.status = "ready"
        self.db.commit()
        self.assertEqual(self.post().status_code, 200)
        self.dispatch.assert_called_once()

    def test_recent_marker_is_untouched_and_stale_marker_is_terminal_on_read(self):
        self.upload.status = "processing"
        recent = datetime.utcnow()
        self.upload.processing_started_at = recent
        self.db.commit()
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.client.get(self.read_url, headers=self.headers).json()["status"], "processing")
        self.db.refresh(self.upload)
        self.assertEqual(self.upload.processing_started_at, recent)
        self.upload.processing_started_at = datetime.utcnow() - STUCK_AFTER - timedelta(seconds=1)
        self.db.commit()
        response = self.client.get(self.read_url, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "error")
        self.assertEqual(response.json()["processing_error"], ORPHANED_PROCESSING_ERROR)
        self.assertEqual(self.post().status_code, 409)
        self.db.refresh(self.upload)
        self.assertIsNotNone(self.upload.processing_started_at)
        self.assertEqual(self.upload.events_info, {"teams_swapped": True})
        self.assertEqual(self.db.query(FilmSegment).count(), 1)
        self.assertEqual(self.db.query(Clip).count(), 1)
        self.assertEqual(self.db.query(ShotEvent).one().status, "confirmed")
        self.dispatch.assert_not_called()

    def test_background_poller_discovers_stale_marker_without_dispatch(self):
        self.upload.status = "processing"
        self.upload.processing_started_at = datetime.utcnow() - STUCK_AFTER - timedelta(seconds=1)
        self.db.commit()
        service = FilmProcessingService(self.db)
        with patch("app.services.film_import.refresh_pending_imports"), patch.object(service, "start") as start:
            service.refresh_pending()
        start.assert_not_called()
        self.db.refresh(self.upload)
        self.assertEqual(self.upload.status, "error")
        self.assertEqual(self.upload.processing_error, ORPHANED_PROCESSING_ERROR)
