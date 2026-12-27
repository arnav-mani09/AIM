import importlib.util
import io
from pathlib import Path
import unittest
from unittest.mock import patch

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError


class PossessionTeamMigrationTest(unittest.TestCase):
    def migration(self):
        source = Path(__file__).resolve().parents[1] / "alembic/versions/0023_possession_team_ownership.py"
        specification = importlib.util.spec_from_file_location("possession_team_migration", source)
        migration = importlib.util.module_from_spec(specification)
        specification.loader.exec_module(migration)
        return migration

    def test_postgresql_ddl_is_additive_without_guessed_ownership(self):
        migration = self.migration()
        self.assertEqual((migration.revision, migration.down_revision), ("0023", "0022"))
        output = io.StringIO()
        operations = Operations(MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output}))
        with patch.object(migration, "op", operations):
            migration.upgrade()
        statements = output.getvalue()
        self.assertIn("ALTER TABLE possession ADD COLUMN team_id INTEGER", statements)
        self.assertIn("fk_possession_team_id_team FOREIGN KEY(team_id) REFERENCES team (id)", statements)
        self.assertNotIn("team_id INTEGER NOT NULL", statements)
        self.assertNotIn("UPDATE possession", statements)
        self.assertNotIn("DELETE", statements)

    def test_sqlite_enforced_foreign_keys_reject_batch_before_schema_changes(self):
        migration = self.migration()
        for direction in ("upgrade", "downgrade"):
            with self.subTest(direction=direction):
                engine = create_engine("sqlite://")
                self.addCleanup(engine.dispose)
                with engine.begin() as connection:
                    connection.execute(text("PRAGMA foreign_keys=ON"))
                    connection.execute(text("CREATE TABLE team (id INTEGER PRIMARY KEY)"))
                    ownership = (", team_id INTEGER, CONSTRAINT fk_possession_team_id_team FOREIGN KEY(team_id) REFERENCES team(id)"
                                 if direction == "downgrade" else "")
                    connection.execute(text(f"CREATE TABLE possession (id INTEGER PRIMARY KEY, label VARCHAR NOT NULL{ownership})"))
                    connection.execute(text("INSERT INTO possession (id, label) VALUES (1, 'Legacy event')"))
                    connection.execute(text("CREATE TABLE clip_possession_link (possession_id INTEGER REFERENCES possession(id) ON DELETE CASCADE)"))
                    connection.execute(text("CREATE TABLE manual_event_request (possession_id INTEGER REFERENCES possession(id) ON DELETE SET NULL)"))
                    connection.execute(text("INSERT INTO clip_possession_link VALUES (1)"))
                    connection.execute(text("INSERT INTO manual_event_request VALUES (1)"))
                    schema_query = text("SELECT sql FROM sqlite_master WHERE type='table' AND name='possession'")
                    schema_before = connection.execute(schema_query).scalar()
                    operations = Operations(MigrationContext.configure(connection))
                    with patch.object(migration, "op", operations):
                        with self.assertRaisesRegex(RuntimeError, "foreign_keys=OFF"):
                            getattr(migration, direction)()
                    self.assertEqual(connection.execute(schema_query).scalar(), schema_before)
                    self.assertEqual(connection.execute(text("SELECT * FROM clip_possession_link")).all(), [(1,)])
                    self.assertEqual(connection.execute(text("SELECT * FROM manual_event_request")).all(), [(1,)])

    def test_sqlite_roundtrip_preserves_legacy_rows_and_incoming_references(self):
        migration = self.migration()
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            self.assertEqual(connection.execute(text("PRAGMA foreign_keys")).scalar(), 0)
            connection.execute(text("CREATE TABLE team (id INTEGER PRIMARY KEY)"))
            connection.execute(text("INSERT INTO team VALUES (1)"))
            connection.execute(text("CREATE TABLE possession (id INTEGER PRIMARY KEY, label VARCHAR NOT NULL)"))
            connection.execute(text("INSERT INTO possession VALUES (1, 'Legacy unassigned')"))
            connection.execute(text("CREATE TABLE clip_possession_link (possession_id INTEGER REFERENCES possession(id) ON DELETE CASCADE)"))
            connection.execute(text("CREATE TABLE manual_event_request (possession_id INTEGER REFERENCES possession(id) ON DELETE SET NULL)"))
            connection.execute(text("INSERT INTO clip_possession_link VALUES (1)"))
            connection.execute(text("INSERT INTO manual_event_request VALUES (1)"))
            operations = Operations(MigrationContext.configure(connection))
            with patch.object(migration, "op", operations):
                migration.upgrade()
                columns = {column["name"]: column for column in inspect(connection).get_columns("possession")}
                self.assertTrue(columns["team_id"]["nullable"])
                self.assertEqual(connection.execute(text("SELECT id, label, team_id FROM possession")).all(),
                                 [(1, "Legacy unassigned", None)])
                foreign_keys = inspect(connection).get_foreign_keys("possession")
                self.assertEqual(foreign_keys[0]["name"], "fk_possession_team_id_team")
                self.assertEqual(foreign_keys[0]["constrained_columns"], ["team_id"])
                connection.execute(text("INSERT INTO possession VALUES (2, 'Owned team event', 1)"))
                self.assertEqual(connection.execute(text("PRAGMA foreign_key_check")).all(), [])
                migration.downgrade()
            self.assertEqual({column["name"] for column in inspect(connection).get_columns("possession")}, {"id", "label"})
            self.assertEqual(connection.execute(text("SELECT id, label FROM possession ORDER BY id")).all(),
                             [(1, "Legacy unassigned"), (2, "Owned team event")])
            self.assertEqual(connection.execute(text("SELECT * FROM clip_possession_link")).all(), [(1,)])
            self.assertEqual(connection.execute(text("SELECT * FROM manual_event_request")).all(), [(1,)])
            self.assertEqual(connection.execute(text("PRAGMA foreign_key_check")).all(), [])

    def test_sqlite_new_foreign_key_is_enforced_after_restoring_enforcement(self):
        migration = self.migration()
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE team (id INTEGER PRIMARY KEY)"))
            connection.execute(text("CREATE TABLE possession (id INTEGER PRIMARY KEY, label VARCHAR NOT NULL)"))
            with patch.object(migration, "op", Operations(MigrationContext.configure(connection))):
                migration.upgrade()
        with engine.begin() as connection:
            connection.execute(text("PRAGMA foreign_keys=ON"))
            self.assertEqual(connection.execute(text("PRAGMA foreign_keys")).scalar(), 1)
            with self.assertRaises(IntegrityError):
                connection.execute(text("INSERT INTO possession VALUES (1, 'Invalid team', 999)"))


if __name__ == "__main__":
    unittest.main()
