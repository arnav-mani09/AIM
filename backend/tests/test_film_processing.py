import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

import threading
import unittest
from contextlib import ExitStack
from datetime import datetime
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.db.base_class import Base
from app.models import GameUpload, Team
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
    def test_repeated_start_retains_original_job(self):
        self.service().start_events(self.upload_id)
        started = self.db.get(GameUpload, self.upload_id).events_started_at
        self.service().start_events(self.upload_id)
        self.function.spawn.assert_called_once_with(
            "game.tracks.json", "white", "blue", environment="development",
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
        self.assertIn("worker unavailable", upload.events_error)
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
