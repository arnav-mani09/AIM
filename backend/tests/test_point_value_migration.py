import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text


class PointValueMigrationTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[1]
        path = self.root / "alembic/versions/0018_shot_point_value_source.py"
        spec = importlib.util.spec_from_file_location("point_value_migration", path)
        self.migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.migration)

    def test_upgrade_preserves_legacy_rows_without_inventing_provenance(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE shot_event (id INTEGER PRIMARY KEY, shot_type TEXT NOT NULL, original TEXT)"))
            connection.execute(text("INSERT INTO shot_event VALUES (:id, :kind, :original)"), [
                {"id": 1, "kind": "fg2", "original": '{"version":4}'},
                {"id": 2, "kind": "fg3", "original": None},
            ])
            operations = Operations(MigrationContext.configure(connection))
            with patch.object(self.migration, "op", operations):
                self.migration.upgrade()
                self.assertEqual(connection.execute(text(
                    "SELECT id, shot_type, original, point_value_source FROM shot_event ORDER BY id"
                )).all(), [(1, "fg2", '{"version":4}', None), (2, "fg3", None, None)])
                column = next(column for column in inspect(connection).get_columns("shot_event")
                              if column["name"] == "point_value_source")
                self.assertTrue(column["nullable"])
                self.assertIsNone(column["default"])
                self.migration.downgrade()
            self.assertNotIn("point_value_source", {column["name"] for column in inspect(connection).get_columns("shot_event")})
            self.assertEqual(connection.execute(text("SELECT id, shot_type, original FROM shot_event ORDER BY id")).all(),
                             [(1, "fg2", '{"version":4}'), (2, "fg3", None)])

    def test_single_head_and_postgresql_ddl_without_connections(self):
        config = Config()
        config.set_main_option("script_location", str(self.root / "alembic"))
        self.assertEqual(ScriptDirectory.from_config(config).get_heads(), ["0018"])
        self.assertEqual(self.migration.down_revision, "0017")
        output = io.StringIO()
        operations = Operations(MigrationContext.configure(dialect_name="postgresql", opts={
            "as_sql": True, "output_buffer": output,
        }))
        with patch.object(self.migration, "op", operations):
            self.migration.upgrade()
            self.migration.downgrade()
        self.assertIn("ALTER TABLE shot_event ADD COLUMN point_value_source VARCHAR", output.getvalue())
        self.assertIn("ALTER TABLE shot_event DROP COLUMN point_value_source", output.getvalue())
        self.assertNotIn("UPDATE", output.getvalue())


if __name__ == "__main__":
    unittest.main()
