from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from botocore.exceptions import BotoCoreError, ClientError

from app.services import email


class EmailLoggingTest(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(
            aws_access_key_id=None, aws_secret_access_key=None, aws_region=None,
            email_from_address="sender@example.com", frontend_base_url="https://frontend.invalid/",
        )
        self.recipient = "private-coach@example.com"
        self.token = "synthetic-private-verification-token"
        self.transport = Mock()
        self.provider = Mock()
        self.provider.client.return_value = self.transport
        settings_patch = patch.object(email, "get_settings", return_value=self.settings)
        provider_patch = patch.object(email, "boto3", self.provider)
        settings_patch.start()
        provider_patch.start()
        self.addCleanup(settings_patch.stop)
        self.addCleanup(provider_patch.stop)
        network = patch("socket.socket.connect", side_effect=AssertionError("Network forbidden"))
        network.start()
        self.addCleanup(network.stop)

    def configured_service(self):
        self.settings.aws_access_key_id = "synthetic-access-key"
        self.settings.aws_secret_access_key = "synthetic-secret-key"
        self.settings.aws_region = "synthetic-region"
        return email.EmailService()

    def assert_private(self, output):
        for private in (self.recipient, self.token, self.settings.frontend_base_url, "Body:", "href="):
            self.assertNotIn(private, output)

    def test_unconfigured_verification_delivery_does_not_log_account_or_link(self):
        output = StringIO()
        with redirect_stdout(output):
            email.EmailService().send_verification_email(self.recipient, self.token)
        self.assert_private(output.getvalue())
        self.assertIn("not configured", output.getvalue())
        self.assertIn("not sent", output.getvalue())
        self.provider.client.assert_not_called()

    def test_unconfigured_password_reset_does_not_log_account_or_link(self):
        output = StringIO()
        with redirect_stdout(output):
            email.EmailService().send_password_reset_email(self.recipient, self.token)
        self.assert_private(output.getvalue())
        self.provider.client.assert_not_called()

    def test_successful_delivery_preserves_message_and_keeps_logs_private(self):
        service = self.configured_service()
        output = StringIO()
        with redirect_stdout(output):
            service.send_verification_email(self.recipient, self.token)
        self.assert_private(output.getvalue())
        message = self.transport.send_email.call_args.kwargs
        self.assertEqual(message["Source"], "sender@example.com")
        self.assertEqual(message["Destination"], {"ToAddresses": [self.recipient]})
        self.assertIn(f"https://frontend.invalid/auth/verify?token={self.token}", message["Message"]["Body"]["Html"]["Data"])

    def test_provider_error_details_and_recipient_are_not_printed(self):
        service = self.configured_service()
        failure = ClientError({"Error": {"Code": "SyntheticFailure", "Message": f"{self.recipient} {self.token}"}}, "SendEmail")
        self.transport.send_email.side_effect = failure
        output = StringIO()
        with redirect_stdout(output), self.assertRaises(ClientError) as raised:
            service.send_verification_email(self.recipient, self.token)
        self.assertIs(raised.exception, failure)
        self.assert_private(output.getvalue())
        self.assertIn("Delivery failed", output.getvalue())

    def test_transport_errors_are_not_swallowed_or_printed_in_full(self):
        service = self.configured_service()
        failure = BotoCoreError()
        self.transport.send_email.side_effect = failure
        output = StringIO()
        with redirect_stdout(output), self.assertRaises(BotoCoreError) as raised:
            service.send_password_reset_email(self.recipient, self.token)
        self.assertIs(raised.exception, failure)
        self.assert_private(output.getvalue())
        self.assertIn("Delivery failed", output.getvalue())


if __name__ == "__main__":
    unittest.main()
