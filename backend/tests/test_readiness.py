import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import readiness
from app.api.deps import get_db_session
from app.models import Base


class ReadinessTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.addCleanup(self.db.close)
        app = FastAPI()
        app.include_router(readiness.router)
        app.dependency_overrides[get_db_session] = lambda: self.db
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.statements = []
        event.listen(self.engine, "before_cursor_execute", self.record)

    def record(self, connection, cursor, statement, parameters, context, executemany):
        self.statements.append(statement)

    def test_compatible_film_columns_are_ready_without_reading_rows(self):
        response = self.client.get("/ready")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "ready")
        self.assertEqual(response.json()["scope"], "film_database")
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(len(self.statements), 1)
        self.assertTrue(self.statements[0].startswith("SELECT"))
        self.assertIn("LIMIT", self.statements[0])
        self.assertIn("film_upload_request", self.statements[0])
        self.assertIn("shot_event.point_value_source", self.statements[0])
        self.assertIn("possession.team_id", self.statements[0])
        for table_name in ("team_creation_request", "game_creation_request", "film_segment_request", "manual_event_request"):
            for column in Base.metadata.tables[table_name].columns:
                self.assertIn(f"{table_name}.{column.name}", self.statements[0])
        self.assertFalse(self.db.in_transaction())

    def test_missing_recovery_tables_are_not_ready(self):
        for table_name in ("team_creation_request", "game_creation_request", "film_segment_request", "manual_event_request"):
            with self.subTest(table=table_name):
                table = Base.metadata.tables[table_name]
                table.drop(self.engine)
                try:
                    response = self.client.get("/ready")
                    self.assertEqual(response.status_code, 503)
                    self.assertEqual(response.headers["cache-control"], "no-store")
                    self.assertNotIn(table_name, response.text)
                    self.assertFalse(self.db.in_transaction())
                finally:
                    table.create(self.engine)

    def test_missing_recovery_columns_are_not_ready(self):
        for table_name in ("team_creation_request", "game_creation_request", "film_segment_request", "manual_event_request"):
            with self.subTest(table=table_name):
                with self.engine.begin() as connection:
                    connection.execute(text(f"ALTER TABLE {table_name} DROP COLUMN fingerprint"))
                try:
                    response = self.client.get("/ready")
                    self.assertEqual(response.status_code, 503)
                    self.assertNotIn("fingerprint", response.text)
                    self.assertFalse(self.db.in_transaction())
                finally:
                    table = Base.metadata.tables[table_name]
                    table.drop(self.engine)
                    table.create(self.engine)

    def test_missing_replay_table_is_not_ready(self):
        with self.engine.begin() as connection:
            connection.execute(text("DROP TABLE film_upload_request"))
        response = self.client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("film_upload_request", response.text)
        self.assertFalse(self.db.in_transaction())

    def test_missing_possession_owner_column_is_not_ready(self):
        with self.engine.begin() as connection:
            connection.execute(text("ALTER TABLE possession RENAME COLUMN team_id TO missing_team_id"))
        response = self.client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertNotIn("team_id", response.text)
        self.assertFalse(self.db.in_transaction())

    def test_missing_replay_column_is_not_ready(self):
        with self.engine.begin() as connection:
            connection.execute(text("ALTER TABLE film_upload_request DROP COLUMN fingerprint"))
        response = self.client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("fingerprint", response.text)
        self.assertFalse(self.db.in_transaction())

    def test_missing_import_column_is_not_ready(self):
        with self.engine.begin() as connection:
            connection.execute(text("ALTER TABLE game_upload DROP COLUMN import_job_id"))
        response = self.client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "not_ready")
        self.assertNotIn("import_job_id", response.text)
        self.assertNotIn("SELECT", response.text)
        self.assertFalse(self.db.in_transaction())

    def test_missing_shot_value_column_is_not_ready(self):
        with self.engine.begin() as connection:
            connection.execute(text("ALTER TABLE shot_event DROP COLUMN point_value_source"))
        response = self.client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("point_value_source", response.text)
        self.assertFalse(self.db.in_transaction())

    def test_missing_shot_table_is_not_ready(self):
        with self.engine.begin() as connection:
            connection.execute(text("DROP TABLE shot_event"))
        self.assertEqual(self.client.get("/ready").status_code, 503)

    def test_missing_film_table_is_not_ready(self):
        with self.engine.begin() as connection:
            connection.execute(text("DROP TABLE game_upload"))
        self.assertEqual(self.client.get("/ready").status_code, 503)

    def test_database_errors_are_sanitized_and_not_cached(self):
        with patch.object(self.db, "execute", side_effect=RuntimeError("private-db password=private-secret")):
            response = self.client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private", response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_cleanup_failure_does_not_expose_details(self):
        with patch.object(self.db, "execute", side_effect=RuntimeError("private-query")), patch.object(
            self.db, "rollback", side_effect=RuntimeError("private-connection"),
        ):
            response = self.client.get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private", response.text)

    def test_main_registers_scoped_readiness_and_retains_liveness(self):
        from app.main import app
        paths = {route.path for route in app.routes}
        self.assertIn("/ready", paths)
        self.assertIn("/health", paths)

    def test_render_health_check_targets_readiness(self):
        configuration = (Path(__file__).resolve().parents[2] / "render.yaml").read_text()
        self.assertIn("healthCheckPath: /ready", configuration)
