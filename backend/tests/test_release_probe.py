import contextlib
import io
import json
import unittest
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError, URLError

from tools import release_probe as probe


class ReleaseProbeTest(unittest.TestCase):
    ready = {"status": "ready", "scope": "film_database", "checks": {"film_database": "compatible"}}

    def test_contract_and_commit(self):
        for health, ready, passed in [
            ({"status": "ok", "commit": "abcdef0"}, self.ready, True),
            ({"status": "ok", "commit": "stale"}, self.ready, False),
            ({"status": "bad", "commit": "abcdef0"}, self.ready, False),
            ({"status": "ok", "commit": "abcdef0"}, {**self.ready, "scope": "other"}, False),
            ({"status": "ok", "commit": "abcdef0"}, {**self.ready, "checks": {}}, False),
            ({"status": "ok", "commit": "abcdef0"}, {**self.ready, "extra": True}, False),
            (None, None, False),
        ]:
            with self.subTest(health=health, ready=ready), patch.object(probe, "bounded_fetch", side_effect=[health, ready]) as fetch:
                report = probe.probe("https://example.test", "abcdef0" + "1" * 33)
                self.assertEqual(report["passed"], passed)
                self.assertFalse(report["release_certified"])
                self.assertEqual([call.args[0] for call in fetch.call_args_list], ["https://example.test/health", "https://example.test/ready"])

    def test_http_is_bounded_and_unauthenticated(self):
        for body, status, expected in [(b'{"status":"ok"}', 200, {"status": "ok"}),
                                       (b'[]', 200, None), (b'bad', 200, None),
                                       (b'x' * (probe.MAX_BODY + 1), 200, None),
                                       (b'{}', 503, None)]:
            with self.subTest(status=status, size=len(body)):
                response = Mock(status=status)
                response.read.return_value = body
                opener = MagicMock()
                opener.open.return_value.__enter__.return_value = response
                with patch.object(probe, "build_opener", return_value=opener) as build:
                    self.assertEqual(probe.fetch("https://example.test/ready"), expected)
                self.assertEqual(build.call_args.args[0].proxies, {})
                self.assertIsInstance(build.call_args.args[1], probe.NoRedirects)
                request = opener.open.call_args.args[0]
                self.assertEqual(request.get_method(), "GET")
                self.assertIsNone(request.get_header("Authorization"))
                self.assertEqual(opener.open.call_args.kwargs["timeout"], 5)
                if status == 200:
                    response.read.assert_called_once_with(probe.MAX_BODY + 1)

    def test_errors_are_redacted(self):
        with patch.object(probe, "build_opener", side_effect=RuntimeError("private-secret")):
            self.assertIsNone(probe.fetch("https://example.test/health"))
        opener = Mock()
        for error in [TimeoutError("private-secret"), URLError("private-secret"),
                      HTTPError("https://private.example", 503, "private-secret", {}, None),
                      HTTPError("https://private.example", 302, "private-secret", {}, None)]:
            opener.open.side_effect = error
            with patch.object(probe, "build_opener", return_value=opener):
                self.assertIsNone(probe.fetch("https://example.test/health"))
        with patch.object(probe, "bounded_fetch", return_value=None), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(probe.main(["--base-url", "https://private.example", "--expected-commit", "abcdef0", "--json"]), 1)
        self.assertNotIn("private", output.getvalue())
        self.assertFalse(json.loads(output.getvalue())["passed"])

    def test_invalid_arguments_never_echo_values(self):
        for value in ["https://user:private@example.test", "http://example.test", "https://example.test/?private=1", "https://example.test/path", "https://example.test/#private", "https://example.test:bad"]:
            with self.subTest(value=value), contextlib.redirect_stderr(io.StringIO()) as output, self.assertRaises(SystemExit) as error:
                probe.main(["--base-url", value, "--expected-commit", "abcdef0"])
            self.assertEqual(error.exception.code, 2)
            self.assertNotIn(value, output.getvalue())

    def test_redirects_are_refused(self):
        self.assertIsNone(probe.NoRedirects().redirect_request(None, None, 302, "", {}, "https://private.example"))

    def test_worker_result_and_eof(self):
        for result in [self.ready, None]:
            context = Mock()
            receiver, sender = Mock(), Mock()
            context.Pipe.return_value = receiver, sender
            receiver.poll.return_value = True
            receiver.recv.return_value = result
            with patch.object(probe.multiprocessing, "get_context", return_value=context):
                self.assertEqual(probe.bounded_fetch("https://example.test/ready"), result)
        receiver.recv.side_effect = EOFError()
        with patch.object(probe.multiprocessing, "get_context", return_value=context):
            self.assertIsNone(probe.bounded_fetch("https://example.test/ready"))

    def test_cli_success_and_invalid_commit(self):
        with patch.object(probe, "bounded_fetch", side_effect=[{"status": "ok", "commit": "abcdef0"}, self.ready]), contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(probe.main(["--base-url", "https://example.test", "--expected-commit", "abcdef0"]), 0)
        self.assertIn("NOT CERTIFIED", output.getvalue())
        for arguments in [["--expected-commit", "private-secret"], ["--unexpected=private-secret"]]:
            with contextlib.redirect_stderr(io.StringIO()) as output, self.assertRaises(SystemExit) as error:
                probe.main(["--base-url", "https://example.test"] + arguments)
            self.assertEqual(error.exception.code, 2)
            self.assertNotIn("private", output.getvalue())

    def test_hard_deadline_terminates_worker(self):
        context = Mock()
        receiver, sender = Mock(), Mock()
        context.Pipe.return_value = receiver, sender
        receiver.poll.return_value = False
        process = context.Process.return_value
        with patch.object(probe.multiprocessing, "get_context", return_value=context):
            self.assertIsNone(probe.bounded_fetch("https://example.test/ready"))
        receiver.poll.assert_called_once_with(probe.DEADLINE)
        process.terminate.assert_called_once()
        process.join.assert_called_once()
        receiver.close.assert_called_once()
        sender.close.assert_called()


if __name__ == "__main__":
    unittest.main()
