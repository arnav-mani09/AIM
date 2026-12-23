import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import deps
from app.api.v1.routes import film
from app.core.security import create_access_token
from app.models import Base, Clip, FilmSegment, GameUpload, ShotEvent, Team, TeamMembership, User
from app.services.film_processing import FilmProcessingService


class AnalysisRecoveryTest(unittest.TestCase):
    def setUp(self):
        blocker = patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden"))
        blocker.start()
        self.addCleanup(blocker.stop)
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.engine = create_engine(f"sqlite:///{directory.name}/recovery.db",
                                    connect_args={"check_same_thread": False, "timeout": 10})
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()
        self.addCleanup(self.db.close)
        team = Team(name="Team")
        other = Team(name="Other")
        coach = User(email="recovery@example.com", hashed_password="unused")
        outsider = User(email="outside@example.com", hashed_password="unused")
        self.db.add_all([team, other, coach, outsider])
        self.db.flush()
        self.db.add_all([TeamMembership(team_id=team.id, user_id=coach.id),
                         TeamMembership(team_id=other.id, user_id=coach.id)])
        self.upload = GameUpload(team_id=team.id, title="Film", status="ready",
                                 storage_url="r2://aim-film/game.mp4", proxy_url="r2://aim-film/proxy.mp4",
                                 duration_seconds=100, detection_status="error", detection_attempts=2,
                                 detection_error="Failed", processing_error="Retain proxy diagnostic")
        self.db.add(self.upload)
        self.db.commit()
        self.url = f"/api/v1/teams/{team.id}/film/{self.upload.id}/events/rerun"
        self.other_url = f"/api/v1/teams/{other.id}/film/{self.upload.id}/events/rerun"
        self.headers = {"Authorization": f"Bearer {create_access_token(str(coach.id))}"}
        self.outsider_headers = {"Authorization": f"Bearer {create_access_token(str(outsider.id))}"}
        app = FastAPI()
        app.include_router(film.router, prefix="/api/v1")

        def get_db():
            with self.Session() as session:
                yield session

        app.dependency_overrides[deps.get_db_session] = get_db
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.settings = SimpleNamespace(detection_enabled=True, r2_bucket="aim-film", modal_film_app="test-film")
        settings = patch("app.services.film_processing.get_settings", return_value=self.settings)
        settings.start()
        self.addCleanup(settings.stop)
        self.worker = Mock()
        self.worker.spawn.return_value = SimpleNamespace(object_id="analysis-call")
        dispatch = patch("app.services.film_processing.modal.Function.from_name", return_value=self.worker)
        self.dispatch = dispatch.start()
        self.addCleanup(dispatch.stop)

    def post(self):
        return self.client.post(self.url, headers=self.headers)

    def test_failed_detection_can_be_explicitly_retried_without_proxy_reset(self):
        response = self.post()
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()["status"], "pending")
        self.db.refresh(self.upload)
        self.assertEqual((self.upload.status, self.upload.proxy_url), ("ready", "r2://aim-film/proxy.mp4"))
        self.assertEqual((self.upload.detection_status, self.upload.detection_attempts), ("running", 3))
        self.assertEqual(self.upload.detection_job_id, "analysis-call")
        self.assertIsNone(self.upload.detection_error)
        self.assertEqual(self.upload.processing_error, "Retain proxy diagnostic")
        self.assertIsNone(self.upload.events_status)
        self.dispatch.assert_called_once_with("test-film", "detect_players")
        self.assertEqual(self.post().status_code, 409)
        self.worker.spawn.assert_called_once()

    def test_ready_fallback_without_detection_can_start_explicitly(self):
        self.upload.detection_status = None
        self.upload.detection_error = None
        self.db.commit()
        self.assertEqual(self.post().status_code, 202)
        self.worker.spawn.assert_called_once()

    def test_disabled_analysis_never_dispatches_either_stage(self):
        self.settings.detection_enabled = False
        for detection in (None, "error", "done"):
            self.upload.detection_status = detection
            self.upload.tracks_url = "r2://aim-film/tracks.json"
            self.db.commit()
            self.assertEqual(self.post().status_code, 409)
        self.worker.spawn.assert_not_called()

    def test_membership_and_team_scope(self):
        self.assertEqual(self.client.post(self.url).status_code, 401)
        self.assertEqual(self.client.post(self.url, headers=self.outsider_headers).status_code, 403)
        self.assertEqual(self.client.post(self.other_url, headers=self.headers).status_code, 404)
        self.worker.spawn.assert_not_called()

    def test_unfinished_sources_and_unresolved_jobs_are_rejected(self):
        for changes in ({"status": "processing"}, {"status": "importing"}, {"status": "error"},
                        {"storage_upload_id": "multipart"}, {"import_job_id": "import"},
                        {"import_started_at": datetime.utcnow()}, {"processing_job_id": "proxy"},
                        {"storage_url": "https://invalid.example/film.mp4"},
                        {"storage_url": "r2://wrong-bucket/film.mp4"}, {"storage_url": "r2://aim-film/"},
                        {"detection_status": "running", "detection_started_at": datetime.utcnow()},
                        {"detection_job_id": "unresolved"}, {"events_status": "running"},
                        {"events_job_id": "unresolved"}, {"detection_status": "done"}):
            with self.subTest(changes=changes):
                previous = {name: getattr(self.upload, name) for name in changes}
                for name, value in changes.items():
                    setattr(self.upload, name, value)
                self.db.commit()
                self.assertEqual(self.post().status_code, 409)
                for name, value in previous.items():
                    setattr(self.upload, name, value)
                self.db.commit()
        self.worker.spawn.assert_not_called()

    def test_concurrent_and_stale_detection_claims_dispatch_once(self):
        def start():
            with self.Session() as session:
                session.get(GameUpload, self.upload.id)
                return FilmProcessingService(session).start_detection(self.upload.id)

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda unused: start(), range(2)))
        self.assertEqual(sorted(results), [False, True])
        self.worker.spawn.assert_called_once()
        self.assertFalse(FilmProcessingService(self.db).start_detection(self.upload.id))

    def test_concurrent_http_attempts_dispatch_once(self):
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(lambda unused: self.post(), range(2)))
        self.assertEqual(sorted(response.status_code for response in responses), [202, 409])
        self.worker.spawn.assert_called_once()

    def test_event_claim_rejects_unresolved_job_even_when_status_is_error(self):
        self.upload.detection_status = "done"
        self.upload.tracks_url = "r2://aim-film/tracks.json"
        self.upload.events_status = "error"
        self.upload.events_job_id = "unresolved-call"
        self.db.commit()
        self.assertFalse(FilmProcessingService(self.db).start_events(self.upload.id))
        self.worker.spawn.assert_not_called()

    def test_concurrent_event_http_attempts_dispatch_once(self):
        self.upload.detection_status = "done"
        self.upload.tracks_url = "r2://aim-film/tracks.json"
        self.db.commit()
        with ThreadPoolExecutor(max_workers=2) as executor:
            responses = list(executor.map(lambda unused: self.post(), range(2)))
        self.assertEqual(sorted(response.status_code for response in responses), [202, 409])
        self.dispatch.assert_called_once_with("test-film", "make_events")
        self.worker.spawn.assert_called_once()

    def test_invalid_completed_tracks_do_not_trigger_expensive_detection(self):
        self.upload.detection_status = "done"
        for tracks in (None, "r2://wrong-bucket/tracks.json", "r2://aim-film/", "https://invalid.example/tracks"):
            self.upload.tracks_url = tracks
            self.db.commit()
            self.assertEqual(self.post().status_code, 409)
        self.worker.spawn.assert_not_called()

    def test_event_rerun_preserves_existing_outputs_and_duplicate_guard(self):
        self.upload.detection_status = "done"
        self.upload.tracks_url = "r2://aim-film/tracks.json"
        self.upload.events_status = "done"
        self.upload.events_url = "r2://aim-film/events.json"
        self.upload.events_info = {"teams_swapped": True}
        self.db.add_all([
            ShotEvent(upload_id=self.upload.id, t=5, team="valley", shot_type="fg2",
                      made=True, confidence=1, status="confirmed", point_value_source="manual"),
            Clip(team_id=self.upload.team_id, source_upload_id=self.upload.id, title="Keep",
                 storage_url="r2://aim-film/clip.mp4"),
            FilmSegment(upload_id=self.upload.id, start_second=1, end_second=10, label="Keep"),
        ])
        self.db.commit()
        response = self.post()
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()["status"], "pending")
        self.assertEqual(response.json()["box_score"]["valley"]["pts"], 2)
        self.assertEqual(response.json()["events"][0]["status"], "confirmed")
        self.assertEqual(self.post().status_code, 409)
        self.db.refresh(self.upload)
        self.assertEqual(self.upload.events_info, {"teams_swapped": True})
        self.assertEqual(self.upload.events_url, "r2://aim-film/events.json")
        self.assertEqual(self.upload.detection_status, "done")
        self.assertEqual(self.db.query(Clip).count(), 1)
        self.assertEqual(self.db.query(FilmSegment).count(), 1)
        self.dispatch.assert_called_once_with("test-film", "make_events")

    def test_legacy_event_rows_remain_visible_without_artifact_url(self):
        self.upload.detection_status = "done"
        self.upload.tracks_url = "r2://aim-film/tracks.json"
        self.upload.events_status = "done"
        self.db.add(ShotEvent(upload_id=self.upload.id, t=5, team="valley", shot_type="fg2",
                              made=True, confidence=1, status="confirmed", point_value_source="manual"))
        self.db.commit()
        response = self.post()
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["box_score"]["valley"]["pts"], 2)

    def test_failed_dispatch_keeps_old_result_and_does_not_poll_retry(self):
        self.upload.events_status = "done"
        self.upload.events_url = "r2://aim-film/events.json"
        self.upload.events_info = {"teams_swapped": True}
        self.db.commit()
        self.worker.spawn.side_effect = RuntimeError("Synthetic dispatch failure")
        self.assertEqual(self.post().status_code, 202)
        self.db.refresh(self.upload)
        self.assertEqual(self.upload.detection_status, "error")
        self.assertEqual(self.upload.events_status, "done")
        self.assertEqual(self.upload.events_url, "r2://aim-film/events.json")
        with patch("app.services.film_import.refresh_pending_imports"):
            FilmProcessingService(self.db).refresh_pending()
        self.worker.spawn.assert_called_once()

    def test_failed_event_dispatch_keeps_previous_score_and_correction(self):
        self.upload.detection_status = "done"
        self.upload.tracks_url = "r2://aim-film/tracks.json"
        self.upload.events_status = "done"
        self.upload.events_url = "r2://aim-film/events.json"
        self.upload.events_info = {"teams_swapped": True}
        self.db.add(ShotEvent(upload_id=self.upload.id, t=5, team="valley", shot_type="fg2",
                              made=True, confidence=1, status="fixed", point_value_source="manual"))
        self.db.commit()
        self.worker.spawn.side_effect = RuntimeError("Synthetic dispatch failure")
        response = self.post()
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["status"], "failed")
        self.assertEqual(response.json()["box_score"]["valley"]["pts"], 2)
        self.assertEqual(response.json()["events"][0]["status"], "fixed")
        self.db.refresh(self.upload)
        self.assertEqual(self.upload.events_url, "r2://aim-film/events.json")
        self.assertEqual(self.upload.events_info, {"teams_swapped": True})
        self.assertEqual(self.upload.detection_status, "done")
