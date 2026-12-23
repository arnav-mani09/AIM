import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from tests import test_film_upload
from app.api.v1.routes import film
from app.models import GameUpload
from botocore.exceptions import BotoCoreError, ClientError


class FilmStorageDiagnosticsTest(unittest.TestCase):
    setUp = test_film_upload.FilmUploadCompletionTest.setUp
    mock = test_film_upload.FilmUploadCompletionTest.mock
    private_message = (
        "https://private.invalid/film.mp4?X-Amz-Signature=private-signature "
        "token=private-token /private/storage/film.mp4 config=private-config"
    )

    def errors(self):
        return (
            film.storage.StorageNotConfigured(self.private_message),
            BotoCoreError(message=self.private_message),
            ClientError({"Error": {"Code": "AccessDenied", "Message": self.private_message}}, "ListParts"),
        )

    def assert_safe(self, diagnostics):
        for marker in ("private.invalid", "private-signature", "private-token",
                       "/private/storage", "private-config"):
            self.assertNotIn(marker, diagnostics)

    def test_storage_failures_keep_response_and_persisted_state_safe(self):
        for error in self.errors():
            with self.subTest(exception=type(error).__name__):
                self.parts.side_effect = error
                output = io.StringIO()
                with redirect_stdout(output), \
                        patch.object(film.sentry_sdk, "capture_exception") as exceptions, \
                        patch.object(film.sentry_sdk, "capture_message") as messages:
                    response = self.client.post(self.url)
                self.assertEqual(response.status_code, 502)
                self.assertEqual(response.json(), {"detail": "Film storage is unavailable, try again"})
                self.db.expire_all()
                upload = self.db.get(GameUpload, self.upload.id)
                self.assertEqual(upload.status, "uploading")
                self.assertEqual(upload.storage_upload_id, "multipart-1")
                self.assertIsNone(upload.processing_error)
                self.assertIsNone(upload.detection_error)
                self.assertIsNone(upload.events_error)
                message = f"[FILM] Storage operation failed ({type(error).__name__})"
                self.assertEqual(output.getvalue(), message + "\n")
                exceptions.assert_not_called()
                messages.assert_called_once_with(message, level="error")
                self.assert_safe(str((response.text, vars(upload), output.getvalue(),
                                      exceptions.call_args_list, messages.call_args_list)))
        self.complete.assert_not_called()
        self.process.assert_not_called()

    def test_helper_retains_caller_exception_chaining(self):
        error = self.errors()[0]
        with redirect_stdout(io.StringIO()), patch.object(film.sentry_sdk, "capture_message"):
            try:
                try:
                    raise error
                except film.storage.StorageNotConfigured as caught:
                    raise film._storage_error(caught) from caught
            except film.HTTPException as response_error:
                self.assertIs(response_error.__cause__, error)
                self.assert_safe(str(response_error.detail))
                self.assertEqual(response_error.status_code, 502)
