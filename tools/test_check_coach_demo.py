import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


SPEC = importlib.util.spec_from_file_location('check_coach_demo', Path(__file__).with_name('check_coach_demo.py'))
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)


class DemoCheckTests(unittest.TestCase):
    def test_environment_does_not_inherit_credentials(self):
        with patch.dict('os.environ', {'AWS_SECRET_ACCESS_KEY': 'private', 'DATABASE_URL': 'private', 'SECRET_KEY': 'private', 'NODE_OPTIONS': 'private'}, clear=True):
            environment = CHECK.clean_environment()
        self.assertNotIn('AWS_SECRET_ACCESS_KEY', environment)
        self.assertNotIn('NODE_OPTIONS', environment)
        self.assertEqual(environment['DATABASE_URL'], 'sqlite://')
        self.assertEqual(environment['HOME'], '/nonexistent')

    def test_backend_guards_precede_application_discovery(self):
        command = CHECK.commands({'backend'})[0][2][-1]
        compile(command, '<backend verification>', 'exec')
        self.assertLess(command.index("patch.object(socket.socket, 'connect'"), command.index('DotEnvSettingsSource'))
        self.assertLess(command.index("'_read_env_files'"), command.index("discover('tests'"))

    def test_pipeline_has_worker_discovery(self):
        command = CHECK.commands({'pipeline'})[0][2][-1]
        compile(command, '<pipeline verification>', 'exec')
        self.assertIn("Path('worker').glob('test_*.py')", command)

    def test_default_checks_and_failure_propagation(self):
        with patch.object(CHECK.shutil, 'which', return_value=None), patch.object(CHECK.subprocess, 'run') as run:
            run.return_value.returncode = 1
            self.assertEqual(CHECK.main([]), 1)
        self.assertEqual(run.call_count, 4)

    def test_missing_executable_is_a_failed_check(self):
        with patch.object(CHECK.shutil, 'which', return_value=None), patch.object(CHECK.subprocess, 'run', side_effect=FileNotFoundError):
            self.assertEqual(CHECK.main(['--suite', 'backend']), 1)

    def test_selected_suite_success_and_sandbox(self):
        with patch.object(CHECK.sys, 'platform', 'darwin'), patch.object(CHECK.shutil, 'which', return_value='/usr/bin/sandbox-exec'), patch.object(CHECK.subprocess, 'run') as run:
            run.return_value.returncode = 0
            self.assertEqual(CHECK.main(['--suite', 'backend', '--suite', 'backend']), 0)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0][:2], ['/usr/bin/sandbox-exec', '-p'])


if __name__ == '__main__':
    unittest.main()
