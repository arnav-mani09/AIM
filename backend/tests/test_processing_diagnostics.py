import io
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import httpx

from tests.test_film_processing import ProcessingFixture
from app.models import GameUpload


class ProcessingDiagnosticsTest(ProcessingFixture):
    private_message = "synthetic-secret https://example.invalid/film.mp4?signature=private /private/film.mov"

    def service(self, db=None):
        service = super().service(db)
        service.settings.detection_enabled = True
        service.settings.model_gateway_url = "https://example.invalid/gateway"
        service.settings.model_gateway_token = "synthetic-token"
        return service

    def check_diagnostics(self, operation):
        output = io.StringIO()
        with redirect_stdout(output), patch("app.services.film_processing.sentry_sdk.capture_exception") as exceptions, \
                patch("app.services.film_processing.sentry_sdk.capture_message") as messages:
            operation()
        upload = self.db.get(GameUpload, self.upload_id)
        diagnostics = str((output.getvalue(), upload.processing_error, upload.detection_error,
                           upload.events_error, exceptions.call_args_list, messages.call_args_list))
        for marker in ("synthetic-secret", "example.invalid/film", "signature=private", "/private/film.mov"):
            self.assertNotIn(marker, diagnostics)
        exceptions.assert_not_called()
        return upload

    def test_collection_failures_do_not_expose_worker_exception_messages(self):
        for stage in ("processing", "detection", "events"):
            with self.subTest(stage=stage):
                upload = self.db.get(GameUpload, self.upload_id)
                setattr(upload, "status" if stage == "processing" else f"{stage}_status",
                        "processing" if stage == "processing" else "running")
                setattr(upload, f"{stage}_job_id", "synthetic-call")
                self.db.commit()
                service = self.service()
                method = service.refresh if stage == "processing" else getattr(service, f"refresh_{stage}")
                with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id:
                    from_id.return_value.get.side_effect = RuntimeError(self.private_message)
                    result = self.check_diagnostics(lambda: method(self.upload_id))
                self.assertEqual(getattr(result, "status" if stage == "processing" else f"{stage}_status"), "error")
                self.assertIsNone(getattr(result, f"{stage}_job_id"))

    def test_dispatch_failures_keep_fallback_and_retry_without_message_leaks(self):
        for stage in ("processing", "detection", "events"):
            with self.subTest(stage=stage):
                upload = self.db.get(GameUpload, self.upload_id)
                upload.status = "processing" if stage == "processing" else "ready"
                upload.processing_started_at = None
                upload.processing_job_id = None
                upload.detection_status = "done" if stage == "events" else None
                upload.processing_error = None
                upload.detection_error = None
                upload.events_error = None
                upload.events_status = "done"
                self.db.commit()
                service = self.service()
                method = service.start if stage == "processing" else getattr(service, f"start_{stage}")
                self.function.spawn.side_effect = RuntimeError(self.private_message)
                with patch.object(service, "process_without_worker") as fallback:
                    result = self.check_diagnostics(lambda: method(self.upload_id))
                if stage == "processing":
                    fallback.assert_called_once_with(self.upload_id)
                else:
                    self.assertEqual(getattr(result, f"{stage}_status"), "error")

    def test_cancel_failure_does_not_expose_provider_message(self):
        with patch("app.services.film_processing.modal.FunctionCall.from_id", side_effect=RuntimeError(self.private_message)):
            self.check_diagnostics(lambda: self.service().cancel_job("synthetic-call"))

    def test_probe_failure_does_not_log_signed_command(self):
        service = self.service()
        error = subprocess.CalledProcessError(1, ["ffprobe", self.private_message])
        with patch("app.services.film_processing.storage.presign_download", return_value=self.private_message), \
                patch("app.services.film_processing.subprocess.run", side_effect=error):
            self.check_diagnostics(lambda: self.assertIsNone(service._probe_duration("r2://aim-film/game.mp4")))

    def test_gateway_failure_does_not_log_private_message(self):
        with patch("app.services.film_processing.httpx.post", side_effect=httpx.HTTPError(self.private_message)):
            self.check_diagnostics(lambda: self.assertEqual(
                self.service()._fetch_model_segments(self.db.get(GameUpload, self.upload_id)), []))

    def test_finish_failure_stores_safe_error_and_still_raises(self):
        service = self.service()
        with patch.object(service, "_fetch_model_segments", return_value=[]), \
                patch.object(self.db, "add", side_effect=RuntimeError(self.private_message)):
            def finish():
                with self.assertRaises(RuntimeError):
                    service._finish(self.db.get(GameUpload, self.upload_id), 30)
            upload = self.check_diagnostics(finish)
        self.assertEqual(upload.status, "error")


if __name__ == "__main__":
    unittest.main()
