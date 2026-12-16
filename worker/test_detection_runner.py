"""Offline execution of the research runner with synthetic job/transport results."""

import ast
from enum import Enum
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


class Status(Enum):
    DEADLINE_EXCEEDED = 1
    UNAVAILABLE = 2
    CANCELLED = 3
    INTERNAL = 4
    UNKNOWN = 5
    PERMISSION_DENIED = 6
    INVALID_ARGUMENT = 7


class GRPCError(Exception):
    def __init__(self, status):
        self.status = status
        super().__init__(status.name)


class ModalConnectionError(Exception):
    pass


class StreamTerminatedError(Exception):
    pass


class DetectionRunnerTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name("run_detection.py")
        tree = ast.parse(path.read_text(), filename=str(path))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
        self.jobs = []
        self.detect = Mock()
        self.detect.spawn.side_effect = self.spawn
        self.lookup = Mock(return_value=self.detect)
        self.sleep = Mock(side_effect=AssertionError("Unexpected retry of a terminal job"))
        self.output = Mock()
        namespace = {
            "modal": SimpleNamespace(Function=SimpleNamespace(from_name=self.lookup)),
            "json": json, "time": SimpleNamespace(sleep=self.sleep), "print": self.output,
            "ModalConnectionError": ModalConnectionError,
            "StreamTerminatedError": StreamTerminatedError, "GRPCError": GRPCError, "Status": Status,
        }
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), namespace)
        self.main = namespace["main"]

    def spawn(self, key, environment):
        job = Mock(object_id=f"synthetic-job-{len(self.jobs)}")
        job.get.return_value = {"tracks_key": f"{key}.tracks.json.gz"}
        self.jobs.append(job)
        return job

    def test_duplicate_keys_start_and_wait_for_each_film_once_in_order(self):
        self.main(["research/first.mp4", "research/second.mp4", "research/first.mp4"])
        self.assertEqual(self.detect.spawn.call_count, 2)
        self.assertEqual([call.args[0] for call in self.detect.spawn.call_args_list],
                         ["research/first.mp4", "research/second.mp4"])
        for job in self.jobs:
            job.get.assert_called_once_with()
        self.sleep.assert_not_called()

    def test_empty_arguments_do_not_contact_modal(self):
        self.main([])
        self.lookup.assert_not_called()

    def test_started_call_id_is_logged_before_a_later_spawn_can_fail(self):
        job = Mock(object_id="recoverable-first-job")
        self.detect.spawn.side_effect = [job, ValueError("second launch failed")]
        with self.assertRaisesRegex(ValueError, "second launch failed"):
            self.main(["research/first.mp4", "research/second.mp4"])
        self.output.assert_called_once_with("started research/first.mp4: recoverable-first-job", flush=True)
        job.get.assert_not_called()

    def test_terminal_job_failures_propagate_without_repolling_or_restarting(self):
        errors = (ValueError("invalid detector"), RuntimeError("decoder failed"),
                  TimeoutError("remote decoder timed out"), PermissionError("denied"))
        for error in errors:
            with self.subTest(error=type(error).__name__):
                self.setUp()
                self.detect.spawn.side_effect = lambda *args, **kwargs: Mock(
                    object_id="terminal-job", get=Mock(side_effect=[error, {"unexpected_retry": True}]))
                with self.assertRaises(type(error)):
                    self.main(["research/failed.mp4"])
                self.detect.spawn.assert_called_once()
                self.sleep.assert_not_called()

    def test_transport_failures_retry_the_same_call_without_new_gpu_job(self):
        job = Mock(object_id="existing-job")
        job.get.side_effect = [ModalConnectionError("connection lost"), StreamTerminatedError(),
                               GRPCError(Status.UNAVAILABLE), {"frames": 10}]
        self.detect.spawn.return_value = job
        self.detect.spawn.side_effect = None
        self.sleep.side_effect = None
        self.main(["research/first.mp4"])
        self.detect.spawn.assert_called_once_with("research/first.mp4", environment="research")
        self.assertEqual(job.get.call_count, 4)
        self.assertEqual([call.args for call in self.sleep.call_args_list], [(30,), (30,), (30,)])
        self.assertTrue(any('{"frames": 10}' in str(call) for call in self.output.call_args_list))

    def test_nonretryable_transport_errors_fail_without_delay(self):
        for status in (Status.PERMISSION_DENIED, Status.INVALID_ARGUMENT):
            with self.subTest(status=status):
                self.setUp()
                job = Mock(object_id="existing-job", get=Mock(side_effect=GRPCError(status)))
                self.detect.spawn.side_effect = None
                self.detect.spawn.return_value = job
                with self.assertRaises(GRPCError):
                    self.main(["research/first.mp4"])
                job.get.assert_called_once_with()
                self.sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
