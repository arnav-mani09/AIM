import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

import threading
import unittest
from contextlib import ExitStack
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from botocore.exceptions import ClientError, NoCredentialsError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.db.base_class import Base
from app.models import FilmSegment, GameUpload, ShotEvent, Team
from app.services import storage
from app.services.film_processing import FilmProcessingService


class ProcessingFixture(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.engine = create_engine(
            f"sqlite:///{self.directory.name}/processing.db",
            connect_args={"check_same_thread": False, "timeout": 5},
        )
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()
        self.addCleanup(self.db.close)
        team = Team(name="Valley")
        self.db.add(team)
        self.db.flush()
        upload = GameUpload(
            team_id=team.id, title="Game", storage_url="r2://aim-film/game.mp4",
            status="ready", tracks_url="r2://aim-film/game.tracks.json",
            detection_status="done", valley_jersey="white", opponent_jersey="blue",
            events_status="done", events_url="r2://aim-film/old.events.json",
            events_info={"teams_swapped": True},
        )
        self.db.add(upload)
        self.db.commit()
        self.upload_id = upload.id
        self.function = Mock()
        self.function.spawn.return_value = SimpleNamespace(object_id="new-call")
        patches = ExitStack()
        self.addCleanup(patches.close)
        patches.enter_context(patch(
            "app.services.film_processing.modal.Function.from_name", return_value=self.function,
        ))
        patches.enter_context(patch("app.services.film_processing.sentry_sdk.capture_exception"))
        patches.enter_context(patch("app.services.film_processing.deployment_environment", return_value="development"))

    def service(self, db=None):
        service = FilmProcessingService(db or self.db)
        service.settings = SimpleNamespace(modal_film_app="test-film")
        return service


class EventLaunchTest(ProcessingFixture):
    def test_event_dispatch_passes_exact_original_film(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.storage_url = "r2://aim-film/teams/9/game.source.MOV"
        upload.proxy_url = "r2://aim-film/teams/9/game.source.proxy-720p.mp4"
        self.db.commit()
        self.service().start_events(self.upload_id)
        self.assertEqual(self.function.spawn.call_args.kwargs.get("film_key"), "teams/9/game.source.MOV")

    def test_event_dispatch_uses_refreshed_source_film(self):
        cached = self.db.get(GameUpload, self.upload_id)
        self.db.refresh(cached)
        with self.Session() as other:
            current = other.get(GameUpload, self.upload_id)
            current.storage_url = "r2://aim-film/teams/9/current.mp4"
            other.commit()
        self.service().start_events(self.upload_id)
        self.assertEqual(self.function.spawn.call_args.kwargs.get("film_key"), "teams/9/current.mp4")

    def test_repeated_start_retains_original_job(self):
        self.service().start_events(self.upload_id)
        started = self.db.get(GameUpload, self.upload_id).events_started_at
        self.service().start_events(self.upload_id)
        self.function.spawn.assert_called_once_with(
            "game.tracks.json", "white", "blue", film_key="game.mp4", environment="development",
        )
        upload = self.db.get(GameUpload, self.upload_id)
        self.assertEqual(upload.events_job_id, "new-call")
        self.assertEqual(upload.events_started_at, started)

    def test_done_upload_can_rerun_without_erasing_results(self):
        self.service().start_events(self.upload_id)
        upload = self.db.get(GameUpload, self.upload_id)
        self.assertEqual(upload.events_status, "running")
        self.assertEqual(upload.events_url, "r2://aim-film/old.events.json")
        self.assertEqual(upload.events_info, {"teams_swapped": True})
        self.assertIsNone(upload.events_error)
        self.assertIsNotNone(upload.events_started_at)

    def test_running_without_job_is_not_implicitly_relaunched(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.events_status = "running"
        self.db.commit()
        self.service().start_events(self.upload_id)
        self.function.spawn.assert_not_called()

    def test_never_started_and_failed_uploads_can_start(self):
        for previous in (None, "error"):
            with self.subTest(previous=previous):
                upload = self.db.get(GameUpload, self.upload_id)
                upload.events_status = previous
                upload.events_error = "previous failure"
                upload.events_job_id = None
                self.db.commit()
                self.service().start_events(self.upload_id)
                self.assertEqual(upload.events_status, "running")
                self.assertIsNone(upload.events_error)
        self.assertEqual(self.function.spawn.call_count, 2)

    def test_missing_upload_and_invalid_tracks_do_not_spawn(self):
        self.service().start_events(self.upload_id + 1)
        for tracks_url in (None, "https://example.invalid/tracks.json"):
            with self.subTest(tracks_url=tracks_url):
                upload = self.db.get(GameUpload, self.upload_id)
                upload.tracks_url = tracks_url
                self.db.commit()
                self.service().start_events(self.upload_id)
                self.assertEqual(upload.events_status, "done")
        self.function.spawn.assert_not_called()

    def test_spawn_failure_allows_retry(self):
        self.function.spawn.side_effect = RuntimeError("worker unavailable")
        self.service().start_events(self.upload_id)
        upload = self.db.get(GameUpload, self.upload_id)
        self.assertEqual(upload.events_status, "error")
        self.assertEqual(upload.events_error, "Could not start the event step. Please retry processing.")
        self.function.spawn.side_effect = None
        self.service().start_events(self.upload_id)
        self.assertEqual(upload.events_status, "running")
        self.assertEqual(upload.events_job_id, "new-call")

    def test_stale_session_cannot_replace_running_job(self):
        stale = self.Session()
        self.addCleanup(stale.close)
        cached = stale.get(GameUpload, self.upload_id)
        self.assertEqual(cached.events_status, "done")
        self.service().start_events(self.upload_id)
        self.service(stale).start_events(self.upload_id)
        self.assertEqual(cached.events_status, "running")
        self.function.spawn.assert_called_once()

    def test_concurrent_starts_spawn_once(self):
        spawning = threading.Event()
        release_spawn = threading.Event()
        second_claim = threading.Event()
        errors = []

        def spawn(*args, **kwargs):
            spawning.set()
            if not release_spawn.wait(5):
                raise RuntimeError("test did not release spawn")
            return SimpleNamespace(object_id="concurrent-call")

        def before_execute(connection, cursor, statement, parameters, context, executemany):
            if threading.current_thread().name == "second-start" and statement.startswith("UPDATE"):
                second_claim.set()

        def start():
            with self.Session() as db:
                try:
                    self.service(db).start_events(self.upload_id)
                except Exception as exc:
                    errors.append(exc)

        self.function.spawn.side_effect = spawn
        event.listen(self.engine, "before_cursor_execute", before_execute)
        first = threading.Thread(target=start, name="first-start")
        second = threading.Thread(target=start, name="second-start")
        try:
            first.start()
            self.assertTrue(spawning.wait(5))
            second.start()
            self.assertTrue(second_claim.wait(5))
        finally:
            release_spawn.set()
            first.join(10)
            if second.ident is not None:
                second.join(10)
            event.remove(self.engine, "before_cursor_execute", before_execute)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(errors, [])
        self.function.spawn.assert_called_once()
        self.db.expire_all()
        self.assertEqual(self.db.get(GameUpload, self.upload_id).events_job_id, "concurrent-call")


class ProxyLaunchTest(ProcessingFixture):
    def setUp(self):
        super().setUp()
        self.db.get(GameUpload, self.upload_id).status = "processing"
        self.db.commit()

    def test_repeated_dispatch_preserves_first_job(self):
        self.service().start(self.upload_id)
        started = self.db.get(GameUpload, self.upload_id).processing_started_at
        self.service().start(self.upload_id)
        self.function.spawn.assert_called_once_with("game.mp4", environment="development")
        upload = self.db.get(GameUpload, self.upload_id)
        self.assertEqual(upload.processing_job_id, "new-call")
        self.assertEqual(upload.processing_started_at, started)
        self.assertEqual(upload.processing_attempts, 1)

    def test_only_finished_sources_awaiting_dispatch_are_claimed(self):
        for status in ("uploading", "importing", "ready", "error", "pending"):
            with self.subTest(status=status):
                self.db.get(GameUpload, self.upload_id).status = status
                self.db.commit()
                self.service().start(self.upload_id)
        self.function.spawn.assert_not_called()

    def test_unfinished_multipart_cannot_dispatch(self):
        self.db.get(GameUpload, self.upload_id).storage_upload_id = "unfinished"
        self.db.commit()
        self.service().start(self.upload_id)
        self.function.spawn.assert_not_called()

    def test_poller_recovers_commit_before_background_dispatch(self):
        service = self.service()
        with patch("app.services.film_import.refresh_pending_imports"), patch.object(service, "refresh"):
            service.refresh_pending()
        self.function.spawn.assert_called_once_with("game.mp4", environment="development")

    def test_local_fallback_in_progress_is_not_dispatched_twice(self):
        self.function.spawn.side_effect = RuntimeError("worker unavailable")
        service = self.service()
        with patch.object(service, "process_without_worker") as fallback:
            service.start(self.upload_id)
            service.start(self.upload_id)
            self.assertEqual(fallback.call_count, 1)
        self.function.spawn.assert_called_once()

    def test_fallback_signing_failure_keeps_completed_film_usable(self):
        failures = (
            storage.StorageNotConfigured("storage unavailable"),
            NoCredentialsError(),
            ClientError({"Error": {"Code": "ServiceUnavailable"}}, "GetObject"),
        )
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                upload = self.db.get(GameUpload, self.upload_id)
                upload.status = "processing"
                upload.processing_started_at = None
                upload.processing_attempts = 0
                upload.detection_status = None
                upload.events_status = None
                self.db.commit()
                self.function.spawn.side_effect = RuntimeError("worker unavailable")
                service = self.service()
                with patch.object(storage, "presign_download", side_effect=failure), \
                        patch("app.services.film_processing.subprocess.run") as probe, \
                        patch.object(service, "_fetch_model_segments") as gateway, \
                        patch("app.services.film_import.refresh_pending_imports"):
                    service.refresh_pending()
                    self.db.expire_all()
                    upload = self.db.get(GameUpload, self.upload_id)
                    self.assertEqual(upload.status, "ready")
                    self.assertIsNone(upload.duration_seconds)
                    self.assertIsNone(upload.processing_job_id)
                    self.assertIsNone(upload.processing_error)
                    self.assertIsNone(upload.detection_status)
                    self.assertIsNone(upload.events_status)
                    self.assertEqual(upload.storage_url, "r2://aim-film/game.mp4")
                    self.assertEqual(self.db.query(FilmSegment).count(), 0)
                    probe.assert_not_called()
                    gateway.assert_not_called()

    def test_stale_session_cannot_overwrite_dispatched_proxy(self):
        stale = self.Session()
        self.addCleanup(stale.close)
        stale.get(GameUpload, self.upload_id)
        self.service().start(self.upload_id)
        self.service(stale).start(self.upload_id)
        self.function.spawn.assert_called_once()

    def test_cancelled_job_can_use_existing_bounded_retry(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.processing_job_id = "old-job"
        upload.processing_attempts = 1
        upload.processing_started_at = datetime.utcnow()
        self.db.commit()
        service = self.service()
        with patch.object(service, "cancel_job"):
            service._give_up_or_retry(upload)
        self.function.spawn.assert_called_once()
        self.assertEqual(upload.processing_attempts, 2)

    def test_invalid_source_and_missing_rows_do_not_dispatch(self):
        self.service().start(self.upload_id + 1)
        upload = self.db.get(GameUpload, self.upload_id)
        upload.storage_url = "https://example.invalid/not-storage.mp4"
        self.db.commit()
        self.service().start(self.upload_id)
        self.function.spawn.assert_not_called()
        self.assertIsNone(self.db.get(GameUpload, self.upload_id).processing_started_at)

    def test_two_proxy_launchers_spawn_once(self):
        spawning = threading.Event()
        release_spawn = threading.Event()
        second_claim = threading.Event()
        errors = []

        def spawn(*args, **kwargs):
            spawning.set()
            if not release_spawn.wait(5):
                raise RuntimeError("test did not release spawn")
            return SimpleNamespace(object_id="concurrent-proxy")

        def before_execute(connection, cursor, statement, parameters, context, executemany):
            if threading.current_thread().name == "second-proxy" and statement.startswith("UPDATE"):
                second_claim.set()

        def start():
            with self.Session() as db:
                try:
                    self.service(db).start(self.upload_id)
                except Exception as error:
                    errors.append(error)

        self.function.spawn.side_effect = spawn
        event.listen(self.engine, "before_cursor_execute", before_execute)
        first = threading.Thread(target=start, name="first-proxy")
        second = threading.Thread(target=start, name="second-proxy")
        try:
            first.start()
            self.assertTrue(spawning.wait(5))
            second.start()
            self.assertTrue(second_claim.wait(5))
        finally:
            release_spawn.set()
            first.join(10)
            if second.ident is not None:
                second.join(10)
            event.remove(self.engine, "before_cursor_execute", before_execute)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(errors, [])
        self.function.spawn.assert_called_once()
        self.db.expire_all()
        self.assertEqual(self.db.get(GameUpload, self.upload_id).processing_job_id, "concurrent-proxy")


class ResultCollectionTest(ProcessingFixture):
    def stale_collector(self, stage, cached_job="old-call"):
        upload = self.db.get(GameUpload, self.upload_id)
        status_field = "status" if stage == "processing" else f"{stage}_status"
        setattr(upload, status_field, "processing" if stage == "processing" else "running")
        setattr(upload, f"{stage}_job_id", cached_job)
        setattr(upload, f"{stage}_started_at", datetime.utcnow() - timedelta(hours=3))
        self.db.commit()
        self.db.refresh(upload)
        with self.Session() as other:
            current = other.get(GameUpload, self.upload_id)
            setattr(current, f"{stage}_job_id", "current-call")
            setattr(current, f"{stage}_started_at", datetime.utcnow())
            if stage == "events":
                current.events_info = {"teams_swapped": False}
            other.commit()
        return upload

    def collect_pending(self, stage, cached_job="old-call"):
        cached = self.stale_collector(stage, cached_job)
        service = self.service()
        service.settings.detection_enabled = False
        method = service.refresh if stage == "processing" else getattr(service, f"refresh_{stage}")
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id, \
                patch.object(service, "cancel_job") as cancel:
            from_id.return_value.get.side_effect = TimeoutError()
            method(self.upload_id)
        from_id.assert_called_once_with("current-call")
        cancel.assert_not_called()
        self.db.refresh(cached)
        self.assertEqual(getattr(cached, f"{stage}_job_id"), "current-call")
        self.assertEqual(getattr(cached, "status" if stage == "processing" else f"{stage}_status"),
                         "processing" if stage == "processing" else "running")

    def test_proxy_collector_uses_current_job_and_start_time(self):
        self.collect_pending("processing")

    def test_detection_collector_uses_current_job_and_start_time(self):
        self.collect_pending("detection")

    def test_events_collector_uses_current_job_and_start_time(self):
        self.collect_pending("events")

    def test_proxy_collector_reloads_previously_missing_job(self):
        self.collect_pending("processing", None)

    def test_detection_collector_reloads_previously_missing_job(self):
        self.collect_pending("detection", None)

    def test_events_collector_reloads_previously_missing_job(self):
        self.collect_pending("events", None)

    def test_event_result_uses_current_team_orientation(self):
        cached = self.stale_collector("events")
        result = {"events_key": "game.tracks.events.json", "events": [
            {"type": "shot", "t": 12, "team": "valley", "shot_type": "fg2", "made": True,
             "confidence": 0.8},
        ]}
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id:
            from_id.return_value.get.return_value = result
            self.service().refresh_events(self.upload_id)
        from_id.assert_called_once_with("current-call")
        self.assertEqual(self.db.query(ShotEvent).one().team, "valley")
        self.assertEqual(cached.events_status, "done")
        self.assertIsNone(cached.events_job_id)

    def test_detection_result_is_collected_from_current_job(self):
        cached = self.stale_collector("detection")
        service = self.service()
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id, \
                patch.object(service, "start_events") as start:
            from_id.return_value.get.return_value = {
                "tracks_key": "game.tracks-test-model.json.gz", "model": "test-model", "tracks": 2, "frames": 5,
            }
            service.refresh_detection(self.upload_id)
        from_id.assert_called_once_with("current-call")
        start.assert_called_once_with(self.upload_id)
        self.assertTrue(cached.tracks_url.endswith("/game.tracks-test-model.json.gz"))
        self.assertEqual(cached.detection_status, "done")

    def test_proxy_result_is_collected_from_current_job(self):
        cached = self.stale_collector("processing")
        service = self.service()
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id, \
                patch.object(service, "_finish") as finish, \
                patch.object(service, "start_detection") as start:
            from_id.return_value.get.return_value = {
                "proxy_key": "game.proxy-720p.mp4", "thumbnail_key": "game.thumb.jpg", "duration_seconds": 60,
            }
            service.refresh(self.upload_id)
        from_id.assert_called_once_with("current-call")
        finish.assert_called_once_with(cached, 60)
        start.assert_called_once_with(self.upload_id)
        self.assertTrue(cached.proxy_url.endswith("/game.proxy-720p.mp4"))


class DetectionLaunchTest(ProcessingFixture):
    def setUp(self):
        super().setUp()
        upload = self.db.get(GameUpload, self.upload_id)
        upload.detection_status = None
        upload.tracks_url = None
        self.db.commit()

    def service(self, db=None):
        service = super().service(db)
        service.settings.detection_enabled = True
        return service

    def test_repeated_dispatch_preserves_first_job_and_attempt(self):
        self.service().start_detection(self.upload_id)
        started = self.db.get(GameUpload, self.upload_id).detection_started_at
        self.service().start_detection(self.upload_id)
        self.function.spawn.assert_called_once_with("game.mp4", environment="development")
        upload = self.db.get(GameUpload, self.upload_id)
        self.assertEqual(upload.detection_job_id, "new-call")
        self.assertEqual(upload.detection_attempts, 1)
        self.assertEqual(upload.detection_started_at, started)

    def test_completed_and_running_detection_are_not_dispatched(self):
        for previous in ("done", "running"):
            with self.subTest(previous=previous):
                self.db.get(GameUpload, self.upload_id).detection_status = previous
                self.db.commit()
                self.service().start_detection(self.upload_id)
        self.function.spawn.assert_not_called()

    def test_only_ready_finished_sources_can_start_detection(self):
        for status in ("uploading", "importing", "processing", "error", "pending"):
            with self.subTest(status=status):
                self.db.get(GameUpload, self.upload_id).status = status
                self.db.commit()
                self.service().start_detection(self.upload_id)
        self.function.spawn.assert_not_called()

    def test_unfinished_multipart_cannot_start_detection(self):
        self.db.get(GameUpload, self.upload_id).storage_upload_id = "unfinished"
        self.db.commit()
        self.service().start_detection(self.upload_id)
        self.function.spawn.assert_not_called()

    def test_stale_session_cannot_replace_current_detection(self):
        stale = self.Session()
        self.addCleanup(stale.close)
        cached = stale.get(GameUpload, self.upload_id)
        self.assertIsNone(cached.detection_status)
        self.service().start_detection(self.upload_id)
        self.service(stale).start_detection(self.upload_id)
        self.function.spawn.assert_called_once()
        self.db.refresh(self.db.get(GameUpload, self.upload_id))
        self.assertEqual(self.db.get(GameUpload, self.upload_id).detection_attempts, 1)

    def test_disabled_detection_does_not_dispatch_or_modify_state(self):
        service = self.service()
        service.settings.detection_enabled = False
        service.start_detection(self.upload_id)
        self.function.spawn.assert_not_called()
        self.assertIsNone(self.db.get(GameUpload, self.upload_id).detection_status)

    def test_failed_dispatch_remains_retryable(self):
        self.function.spawn.side_effect = RuntimeError("worker unavailable")
        self.service().start_detection(self.upload_id)
        self.assertEqual(self.db.get(GameUpload, self.upload_id).detection_status, "error")
        self.function.spawn.side_effect = None
        self.service().start_detection(self.upload_id)
        self.assertEqual(self.db.get(GameUpload, self.upload_id).detection_job_id, "new-call")
        self.assertEqual(self.db.get(GameUpload, self.upload_id).detection_attempts, 2)

    def test_proxy_completion_recovers_interrupted_detection_handoff(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.status = "processing"
        upload.processing_job_id = "proxy-call"
        self.db.commit()
        service = self.service()

        def finish(current, duration):
            current.status = "ready"
            self.db.commit()

        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id, \
                patch.object(service, "_finish", side_effect=finish), \
                patch.object(service, "start_detection", side_effect=RuntimeError("interrupted handoff")):
            from_id.return_value.get.return_value = {
                "proxy_key": "game.proxy-720p.mp4", "thumbnail_key": "game.thumb.jpg", "duration_seconds": 60,
            }
            with self.assertRaisesRegex(RuntimeError, "interrupted handoff"):
                service.refresh(self.upload_id)
        self.db.expire_all()
        self.assertEqual(self.db.get(GameUpload, self.upload_id).detection_status, "pending")
        with patch("app.services.film_import.refresh_pending_imports"), patch(
                "app.services.film_processing.modal.FunctionCall.from_id") as from_id:
            from_id.return_value.get.side_effect = TimeoutError()
            self.service().refresh_pending()
        self.function.spawn.assert_called_once_with("game.mp4", environment="development")
        self.assertEqual(self.db.get(GameUpload, self.upload_id).detection_status, "running")

    def test_detection_completion_recovers_interrupted_events_handoff(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.detection_status = "running"
        upload.detection_job_id = "detect-call"
        upload.events_status = None
        self.db.commit()
        service = self.service()
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id, \
                patch.object(service, "start_events", side_effect=RuntimeError("interrupted handoff")):
            from_id.return_value.get.return_value = {
                "tracks_key": "game.tracks-test-model.json.gz", "model": "test-model", "tracks": 0, "frames": 5,
            }
            with self.assertRaisesRegex(RuntimeError, "interrupted handoff"):
                service.refresh_detection(self.upload_id)
        self.db.expire_all()
        self.assertEqual(self.db.get(GameUpload, self.upload_id).events_status, "pending")
        with patch("app.services.film_import.refresh_pending_imports"), patch(
                "app.services.film_processing.modal.FunctionCall.from_id") as from_id:
            from_id.return_value.get.side_effect = TimeoutError()
            self.service().refresh_pending()
        self.function.spawn.assert_called_once_with("game.tracks-test-model.json.gz", "white", "blue",
                                                    film_key="game.mp4", environment="development")
        self.assertEqual(self.db.get(GameUpload, self.upload_id).events_status, "running")

    def test_polling_does_not_backfill_legacy_or_retry_failed_detection(self):
        for previous in (None, "error", "done"):
            with self.subTest(previous=previous):
                self.db.get(GameUpload, self.upload_id).detection_status = previous
                self.db.commit()
                with patch("app.services.film_import.refresh_pending_imports"):
                    self.service().refresh_pending()
        self.function.spawn.assert_not_called()

    def test_pending_detection_respects_disabled_feature(self):
        self.db.get(GameUpload, self.upload_id).detection_status = "pending"
        self.db.commit()
        service = self.service()
        service.settings.detection_enabled = False
        with patch("app.services.film_import.refresh_pending_imports"):
            service.refresh_pending()
        self.function.spawn.assert_not_called()
        self.assertEqual(self.db.get(GameUpload, self.upload_id).detection_status, "pending")

    def test_invalid_source_and_missing_rows_do_not_claim_attempts(self):
        self.service().start_detection(self.upload_id + 1)
        upload = self.db.get(GameUpload, self.upload_id)
        upload.storage_url = "https://example.invalid/video.mp4"
        self.db.commit()
        self.service().start_detection(self.upload_id)
        self.function.spawn.assert_not_called()
        self.db.refresh(upload)
        self.assertIsNone(upload.detection_status)
        self.assertIsNone(upload.detection_started_at)
        self.assertEqual(upload.detection_attempts, 0)

    def test_pending_events_wait_for_completed_detection_and_tracks(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.events_status = "pending"
        self.db.commit()
        with patch("app.services.film_import.refresh_pending_imports"):
            self.service().refresh_pending()
        self.function.spawn.assert_not_called()

    def test_interrupted_timeout_retry_recovers_with_original_attempt_bound(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.detection_status = "running"
        upload.detection_job_id = "stuck-call"
        upload.detection_started_at = datetime.utcnow() - timedelta(hours=3)
        upload.detection_attempts = 1
        self.db.commit()
        service = self.service()
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id, \
                patch.object(service, "cancel_job") as cancel, \
                patch.object(service, "start_detection", side_effect=RuntimeError("interrupted retry")):
            from_id.return_value.get.side_effect = TimeoutError()
            with self.assertRaisesRegex(RuntimeError, "interrupted retry"):
                service.refresh_detection(self.upload_id)
        cancel.assert_called_once_with("stuck-call")
        self.db.refresh(upload)
        self.assertEqual((upload.detection_status, upload.detection_attempts), ("pending", 1))
        with patch("app.services.film_import.refresh_pending_imports"), patch(
                "app.services.film_processing.modal.FunctionCall.from_id") as from_id:
            from_id.return_value.get.side_effect = TimeoutError()
            self.service().refresh_pending()
        self.function.spawn.assert_called_once()
        self.assertEqual(upload.detection_attempts, 2)
        upload.detection_started_at = datetime.utcnow() - timedelta(hours=3)
        self.db.commit()
        service = self.service()
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id, \
                patch.object(service, "cancel_job"):
            from_id.return_value.get.side_effect = TimeoutError()
            service.refresh_detection(self.upload_id)
        self.assertEqual(upload.detection_status, "error")
        self.assertEqual(upload.detection_attempts, 2)
        self.function.spawn.assert_called_once()

    def test_two_launchers_spawn_detection_once(self):
        spawning = threading.Event()
        release_spawn = threading.Event()
        second_claim = threading.Event()
        errors = []

        def spawn(*args, **kwargs):
            spawning.set()
            if not release_spawn.wait(5):
                raise RuntimeError("test did not release spawn")
            return SimpleNamespace(object_id="concurrent-detection")

        def before_execute(connection, cursor, statement, parameters, context, executemany):
            if threading.current_thread().name == "second-detection" and statement.startswith("UPDATE"):
                second_claim.set()

        def start():
            with self.Session() as db:
                try:
                    self.service(db).start_detection(self.upload_id)
                except Exception as error:
                    errors.append(error)

        self.function.spawn.side_effect = spawn
        event.listen(self.engine, "before_cursor_execute", before_execute)
        first = threading.Thread(target=start, name="first-detection")
        second = threading.Thread(target=start, name="second-detection")
        try:
            first.start()
            self.assertTrue(spawning.wait(5))
            second.start()
            self.assertTrue(second_claim.wait(5))
        finally:
            release_spawn.set()
            first.join(10)
            if second.ident is not None:
                second.join(10)
            event.remove(self.engine, "before_cursor_execute", before_execute)
        self.assertFalse(first.is_alive())
        self.assertFalse(second.is_alive())
        self.assertEqual(errors, [])
        self.function.spawn.assert_called_once()
        self.db.expire_all()
        upload = self.db.get(GameUpload, self.upload_id)
        self.assertEqual(upload.detection_job_id, "concurrent-detection")
        self.assertEqual(upload.detection_attempts, 1)
