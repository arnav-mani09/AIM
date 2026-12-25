import os
from pathlib import Path
import subprocess
import sys
import unittest


class ChatImportIsolationTest(unittest.TestCase):
    def test_collection_restores_settings_network_and_environment(self):
        source = """
import os
import socket
import sys
from pydantic_settings import BaseSettings
from pydantic_settings.sources import DotEnvSettingsSource
sys.path.insert(0, sys.argv[1])
before_environment = dict(os.environ)
before_config = dict(BaseSettings.model_config)
before_dotenv = DotEnvSettingsSource._read_env_files
before_sockets = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.socket.sendto, socket.getaddrinfo)
before_app_modules = {name for name in sys.modules if name == 'app' or name.startswith('app.')}
import tests.test_chat
import tests.test_coach_worker_composed
import tests.test_film_game_recovery
import tests.test_game_creation
import tests.test_team_creation
import tests.test_film_import_game_selection
import tests.test_connected_game_coach_workflow
import tests.test_film_segment_requests
import tests.test_manual_event_requests
import tests.test_manual_event_review
chat_suite = tests.test_chat.load_tests(None, None, None)
worker_suite = tests.test_coach_worker_composed.load_tests(None, None, None)
association_suite = tests.test_film_game_recovery.load_tests(None, None, None)
game_suite = tests.test_game_creation.load_tests(None, None, None)
team_suite = tests.test_team_creation.load_tests(None, None, None)
import_suite = tests.test_film_import_game_selection.load_tests(None, None, None)
connected_suite = tests.test_connected_game_coach_workflow.load_tests(None, None, None)
segment_suite = tests.test_film_segment_requests.load_tests(None, None, None)
manual_suite = tests.test_manual_event_requests.load_tests(None, None, None)
assert manual_suite.countTestCases() == 11, 'Manual event request cases were lost during isolation'
review_suite = tests.test_manual_event_review.load_tests(None, None, None)
assert review_suite.countTestCases() == 6, 'Manual event review cases were lost during isolation'
assert chat_suite.countTestCases() == 14, 'Chat cases were lost during isolation'
assert worker_suite.countTestCases() == 3, 'Worker cases were lost during isolation'
assert association_suite.countTestCases() == 8, 'Association cases were lost during isolation'
assert game_suite.countTestCases() == 15, 'Game creation cases were lost during isolation'
assert team_suite.countTestCases() == 13, 'Team creation cases were lost during isolation'
assert import_suite.countTestCases() == 9, 'Import selection cases were lost during isolation'
assert connected_suite.countTestCases() == 1, 'Connected workflow was lost during isolation'
assert segment_suite.countTestCases() == 18, 'Segment request cases were lost during isolation'
after_app_modules = {name for name in sys.modules if name == 'app' or name.startswith('app.')}
assert after_app_modules == before_app_modules, 'Collection initialized application state'
assert dict(os.environ) == before_environment, 'Collection changed process environment'
assert BaseSettings.model_config == before_config, 'Collection changed settings configuration'
assert DotEnvSettingsSource._read_env_files is before_dotenv, 'Collection retained dotenv patch'
after_sockets = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.socket.sendto, socket.getaddrinfo)
assert all(before is after for before, after in zip(before_sockets, after_sockets)), 'Collection retained socket patch'
from unittest.mock import patch
with patch.object(DotEnvSettingsSource, '_read_env_files', return_value={}):
    from app.core.config import get_settings
    from app.db import session
    from app.api import deps
    original_settings = get_settings()
    original_engine = session.engine
    original_session_factory = session.SessionLocal
    import importlib
    importlib.reload(tests.test_chat)
    importlib.reload(tests.test_coach_worker_composed)
    importlib.reload(tests.test_film_game_recovery)
    importlib.reload(tests.test_game_creation)
    importlib.reload(tests.test_team_creation)
    importlib.reload(tests.test_film_import_game_selection)
    importlib.reload(tests.test_connected_game_coach_workflow)
    importlib.reload(tests.test_film_segment_requests)
    importlib.reload(tests.test_manual_event_requests)
    importlib.reload(tests.test_manual_event_review)
    tests.test_chat.load_tests(None, None, None)
    tests.test_coach_worker_composed.load_tests(None, None, None)
    tests.test_film_game_recovery.load_tests(None, None, None)
    tests.test_game_creation.load_tests(None, None, None)
    tests.test_team_creation.load_tests(None, None, None)
    tests.test_film_import_game_selection.load_tests(None, None, None)
    tests.test_connected_game_coach_workflow.load_tests(None, None, None)
    tests.test_film_segment_requests.load_tests(None, None, None)
    tests.test_manual_event_requests.load_tests(None, None, None)
    tests.test_manual_event_review.load_tests(None, None, None)
    assert get_settings() is original_settings
    assert original_settings.secret_key == 'isolation-test-only'
    assert session.settings is original_settings
    assert deps.settings is original_settings
    assert session.engine is original_engine
    assert session.SessionLocal is original_session_factory
"""
        result = subprocess.run(
            [sys.executable, "-I", "-c", source, str(Path(__file__).resolve().parents[1])],
            env={"PATH": os.environ.get("PATH", os.defpath), "HOME": "/nonexistent",
                 "DATABASE_URL": "sqlite://", "SECRET_KEY": "isolation-test-only",
                 "SENTRY_DSN": "", "AWS_EC2_METADATA_DISABLED": "true",
                 "PYTHONDONTWRITEBYTECODE": "1"},
            capture_output=True, text=True, timeout=30, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
