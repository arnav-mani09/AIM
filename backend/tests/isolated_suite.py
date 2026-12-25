"""Expose individual regressions without importing application state in discovery."""

import ast
import os
from pathlib import Path
import subprocess
import sys
import unittest


BOOTSTRAP = """
import sys
import unittest
from unittest.mock import patch
from contextlib import ExitStack
sys.path.insert(0, sys.argv[1])
from pydantic_settings.sources import DotEnvSettingsSource
with ExitStack() as guards:
    guards.enter_context(patch.object(DotEnvSettingsSource, '_read_env_files', return_value={}))
    for target in ('socket.socket.connect', 'socket.socket.connect_ex', 'socket.create_connection', 'socket.socket.sendto', 'socket.getaddrinfo'):
        guards.enter_context(patch(target, side_effect=AssertionError('Network forbidden')))
    suite = unittest.defaultTestLoader.loadTestsFromName(sys.argv[2])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())
"""


def isolated_cases(module_name):
    root = Path(__file__).resolve().parents[1]
    source = root / Path(*module_name.split('.')).with_suffix('.py')

    def make_test(test_name):
        def run_test(self):
            result = subprocess.run(
                [sys.executable, '-I', '-c', BOOTSTRAP, str(root), test_name],
                cwd=root,
                env={'PATH': os.environ.get('PATH', os.defpath), 'HOME': '/nonexistent',
                     'DATABASE_URL': 'sqlite://', 'SECRET_KEY': 'isolated-test-only',
                     'SENTRY_DSN': '', 'AWS_EC2_METADATA_DISABLED': 'true',
                     'PYTHONDONTWRITEBYTECODE': '1'},
                capture_output=True, text=True, timeout=60, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return run_test

    suite = unittest.TestSuite()
    for declaration in ast.parse(source.read_text()).body:
        if not isinstance(declaration, ast.ClassDef):
            continue
        methods = {
            method.name: make_test(f'{module_name}.{declaration.name}.{method.name}')
            for method in declaration.body
            if isinstance(method, ast.FunctionDef) and method.name.startswith('test_')
        }
        if methods:
            case = type(declaration.name, (unittest.TestCase,), methods)
            suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(case))
    return suite
