from contextlib import ExitStack
from unittest.mock import patch

from tests.test_film_processing import ProcessingFixture
from app.models import GameUpload
from app.services import film_import


class PendingJobIsolationTest(ProcessingFixture):
    stages = {
        "start": {"status": "processing"},
        "refresh": {"status": "processing", "processing_job_id": "proxy-call"},
        "start_detection": {"status": "ready", "detection_status": "pending"},
        "refresh_detection": {"status": "ready", "detection_status": "running", "detection_job_id": "detect-call"},
        "start_events": {"status": "ready", "detection_status": "done", "tracks_url": "r2://aim-film/game.tracks.json",
                         "events_status": "pending"},
        "refresh_events": {"status": "ready", "events_status": "running", "events_job_id": "events-call"},
    }

    def prepare_pair(self, fields):
        first = self.db.get(GameUpload, self.upload_id)
        first.status = "ready"
        first.tracks_url = None
        first.detection_status = None
        first.events_status = None
        for name, value in fields.items():
            setattr(first, name, value)
        second = GameUpload(team_id=first.team_id, title="Second", storage_url="r2://aim-film/second.mp4", **fields)
        self.db.add(second)
        self.db.commit()
        return {first.id, second.id}

    def verify_isolation(self, stage, database_failure=False):
        upload_ids = self.prepare_pair(self.stages[stage])
        visited = []

        def handle(upload_id):
            visited.append(upload_id)
            upload = self.db.get(GameUpload, upload_id)
            if len(visited) == 1:
                upload.title = "uncommitted change"
                if database_failure:
                    self.db.add(GameUpload(team_id=upload.team_id, title=None, storage_url="invalid"))
                    self.db.flush()
                raise RuntimeError("private-source-token")
            self.assertNotEqual(self.db.get(GameUpload, visited[0]).title, "uncommitted change")
            upload.notes = "completed by poll"
            self.db.commit()

        service = self.service()
        with ExitStack() as stack:
            for method in self.stages:
                stack.enter_context(patch.object(service, method, side_effect=handle if method == stage else None))
            capture = stack.enter_context(patch("app.services.film_processing.sentry_sdk.capture_message"))
            stack.enter_context(patch("builtins.print"))
            service.refresh_pending()
        self.assertEqual(set(visited), upload_ids)
        self.assertEqual(len(visited), 2)
        self.assertEqual(self.db.get(GameUpload, visited[1]).notes, "completed by poll")
        self.assertEqual(capture.call_count, 1)
        self.assertNotIn("private-source-token", str(capture.call_args))

    def test_proxy_dispatch_isolation(self):
        self.verify_isolation("start")

    def test_proxy_collection_isolation(self):
        self.verify_isolation("refresh")

    def test_detection_dispatch_isolation(self):
        self.verify_isolation("start_detection")

    def test_detection_collection_isolation(self):
        self.verify_isolation("refresh_detection")

    def test_event_dispatch_isolation(self):
        self.verify_isolation("start_events")

    def test_event_collection_isolation(self):
        self.verify_isolation("refresh_events")

    def test_failed_database_transaction_is_rolled_back(self):
        self.verify_isolation("start", database_failure=True)

    def test_proxy_failure_does_not_block_later_event_phase(self):
        upload_ids = self.prepare_pair(self.stages["start"])
        first_id, second_id = sorted(upload_ids)
        later = self.db.get(GameUpload, second_id)
        later.status = "ready"
        later.detection_status = "done"
        later.tracks_url = "r2://aim-film/second.tracks.json"
        later.events_status = "pending"
        self.db.commit()
        service = self.service()
        with patch.object(service, "start", side_effect=RuntimeError("private-source-token")) as start, \
                patch.object(service, "start_events") as events, \
                patch("app.services.film_processing.sentry_sdk.capture_message"), patch("builtins.print"):
            service.refresh_pending()
        start.assert_called_once_with(first_id)
        events.assert_called_once_with(second_id)

    def test_process_interrupt_is_not_swallowed(self):
        self.prepare_pair(self.stages["start"])
        service = self.service()
        with patch.object(service, "start", side_effect=KeyboardInterrupt), \
                self.assertRaises(KeyboardInterrupt):
            service.refresh_pending()

    def test_import_collection_isolation(self):
        upload_ids = self.prepare_pair({"status": "importing"})
        visited = []

        def refresh(db, upload_id):
            visited.append(upload_id)
            upload = db.get(GameUpload, upload_id)
            if len(visited) == 1:
                upload.title = "uncommitted import"
                raise RuntimeError("private-source-token")
            self.assertNotEqual(db.get(GameUpload, visited[0]).title, "uncommitted import")
            upload.status = "processing"
            db.commit()

        with patch.object(film_import, "refresh_import", side_effect=refresh), \
                patch("app.services.film_processing.sentry_sdk.capture_message") as capture, \
                patch("builtins.print"):
            film_import.refresh_pending_imports(self.db)
        self.assertEqual(set(visited), upload_ids)
        self.assertEqual(len(visited), 2)
        self.assertEqual(self.db.get(GameUpload, visited[1]).status, "processing")
        self.assertEqual(capture.call_count, 1)
        self.assertNotIn("private-source-token", str(capture.call_args))
