#!/usr/bin/env python3
"""Run local coach-demo regressions without using service credentials."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
PYTHON_GUARD = """
import socket
import unittest
from pathlib import Path
from unittest.mock import patch

def denied(*args, **kwargs):
    raise AssertionError('Coach demo verification: network forbidden')

with patch.object(socket.socket, 'connect', denied), \\
     patch.object(socket.socket, 'connect_ex', denied), \\
     patch.object(socket, 'create_connection', denied), \\
     patch.object(socket.socket, 'sendto', denied), \\
     patch.object(socket, 'getaddrinfo', denied):
{body}
"""
BACKEND_BODY = """    from pydantic_settings.sources import DotEnvSettingsSource
    with patch.object(DotEnvSettingsSource, '_read_env_files', return_value={}):
        suite = unittest.defaultTestLoader.discover('tests', pattern='test_*.py')
        result = unittest.TextTestRunner(verbosity=1).run(suite)
        raise SystemExit(not result.wasSuccessful())
"""
PIPELINE_BODY = """    loader = unittest.TestLoader()
    suite = loader.discover('ml/tools', pattern='test_*.py')
    for path in sorted(Path('worker').glob('test_*.py')):
        suite.addTests(loader.loadTestsFromName('worker.' + path.stem))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    raise SystemExit(not result.wasSuccessful())
"""


def clean_environment():
    return {
        'PATH': os.environ.get('PATH', os.defpath),
        'HOME': '/nonexistent',
        'PYTHONDONTWRITEBYTECODE': '1',
        'DATABASE_URL': 'sqlite://',
        'SECRET_KEY': 'offline-smoke-only-not-a-real-secret',
        'SENTRY_DSN': '',
        'NEXT_PUBLIC_SENTRY_DSN': '',
        'SENTRY_AUTH_TOKEN': '',
        'NEXT_TELEMETRY_DISABLED': '1',
        'NEXT_PUBLIC_BASE_URL': 'http://127.0.0.1:8000',
        'AWS_EC2_METADATA_DISABLED': 'true',
        'DETECTION_ENABLED': 'false',
        'OMP_NUM_THREADS': '4',
        'MKL_NUM_THREADS': '4',
        'PYTHONPATH': str(ROOT / 'ml' / 'tools'),
    }


def commands(suites):
    checks = []
    if 'backend' in suites:
        checks.append(('backend', ROOT / 'backend', [str(ROOT / 'backend/.venv/bin/python'), '-c', PYTHON_GUARD.format(body=BACKEND_BODY)]))
    if 'frontend' in suites:
        checks.append(('frontend reliability', ROOT / 'aim-app', ['npm', 'run', 'test:reliability']))
        checks.append(('frontend TypeScript', ROOT / 'aim-app', [str(ROOT / 'aim-app/node_modules/.bin/tsc'), '--noEmit', '--incremental', 'false']))
    if 'pipeline' in suites:
        checks.append(('ML/worker', ROOT, [str(ROOT / 'ml/.venv/bin/python'), '-c', PYTHON_GUARD.format(body=PIPELINE_BODY)]))
    return checks


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', action='append', choices=['backend', 'frontend', 'pipeline'], help='Repeat to select suites; defaults to all.')
    args = parser.parse_args(argv)
    checks = commands(set(args.suite or ['backend', 'frontend', 'pipeline']))
    sandbox = shutil.which('sandbox-exec') if sys.platform == 'darwin' else None
    print('Local synthetic regressions only; not live readiness or basketball accuracy.', flush=True)
    print('Python socket guards enabled. ' + ('OS network denial enabled.' if sandbox else 'No OS network sandbox available; child processes are not network-isolated.'), flush=True)
    failures = []
    for label, directory, command in checks:
        print(f'\n=== {label} ===', flush=True)
        if sandbox:
            command = [sandbox, '-p', '(version 1) (allow default) (deny network*)', *command]
        try:
            result = subprocess.run(command, cwd=directory, env=clean_environment(), check=False)
            if result.returncode:
                failures.append(label)
        except OSError:
            print('Could not start check. Install the documented local dependencies first.', flush=True)
            failures.append(label)
    print(f'\n{len(checks) - len(failures)}/{len(checks)} local checks passed.', flush=True)
    if failures:
        print('Failed: ' + ', '.join(failures), flush=True)
    print('Live migrations, storage, email, worker, browser playback and independent accuracy remain separate gates.', flush=True)
    return int(bool(failures))


if __name__ == '__main__':
    raise SystemExit(main())
