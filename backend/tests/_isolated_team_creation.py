from concurrent.futures import ThreadPoolExecutor
import importlib.util
import io
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker

from app.api import deps
from app.api.v1.routes.teams import create_team, router
from app.models import Base, Team, TeamCreationRequest, TeamMembership, User
from app.schemas.team import TeamCreate


class TeamCreationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="aim-team-create-")
        self.addCleanup(directory.cleanup)
        self.engine = create_engine(f"sqlite:///{directory.name}/teams.db", connect_args={"timeout": 10})
        self.addCleanup(self.engine.dispose)

        @event.listens_for(self.engine, "connect")
        def foreign_keys(connection, record):
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as db:
            db.add_all([User(email=f"team-{index}@example.com", hashed_password="unused") for index in range(2)])
            db.commit()
            self.users = [user.id for user in db.query(User).order_by(User.id)]
        app = FastAPI()
        app.include_router(router)

        def get_db():
            with self.Session() as db:
                yield db

        app.dependency_overrides[deps.get_db_session] = get_db
        app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.users[0])
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.key = str(uuid4())

    def create(self, payload, user=0):
        with self.Session() as db:
            return create_team(TeamCreate(**payload), db, SimpleNamespace(id=self.users[user])).id

    def counts(self):
        with self.Session() as db:
            return tuple(db.query(model).count() for model in (Team, TeamMembership, TeamCreationRequest))

    def test_lost_response_replay_returns_original_membership_and_contract(self):
        payload = {"name": "Falcons", "client_request_id": self.key}
        first = self.client.post("/teams", json=payload)
        retry = self.client.post("/teams", json={**payload, "level": None, "season_label": None})
        self.assertEqual(first.status_code, 201)
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(first.json(), retry.json())
        self.assertEqual(first.json()["role"], "coach")
        self.assertTrue(first.json()["can_manage_roster"])
        self.assertNotIn("client_request_id", first.json()["team"])
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_uuid_normalization_and_validation(self):
        first = self.create({"name": "Falcons", "client_request_id": self.key.upper()})
        self.assertEqual(first, self.create({"name": "Falcons", "client_request_id": self.key}))
        for invalid in ("", "not-a-uuid", 123):
            self.assertEqual(self.client.post("/teams", json={"name": "Falcons", "client_request_id": invalid}).status_code, 422)
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_changed_payload_rejected_for_every_team_field(self):
        payload = {"name": "Falcons", "level": "Varsity", "season_label": "2026", "client_request_id": self.key}
        self.create(payload)
        for field in ("name", "level", "season_label"):
            with self.subTest(field=field):
                response = self.client.post("/teams", json={**payload, field: "Different"})
                self.assertEqual(response.status_code, 409)
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_creator_scope_and_distinct_keys_allow_identical_names(self):
        payload = {"name": "Falcons", "client_request_id": self.key}
        self.assertNotEqual(self.create(payload), self.create(payload, user=1))
        self.create({**payload, "client_request_id": str(uuid4())})
        self.assertEqual(self.counts(), (3, 3, 3))

    def test_legacy_omitted_or_null_key_remains_unconditional(self):
        for payload in ({"name": "Falcons"}, {"name": "Falcons", "client_request_id": None}):
            self.create(payload)
            self.create(payload)
        self.assertEqual(self.counts(), (4, 4, 0))

    def test_failed_membership_insert_rolls_back_reservation_and_team(self):
        def fail(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO team_membership"):
                raise RuntimeError("Synthetic failure")

        event.listen(self.engine, "before_cursor_execute", fail)
        try:
            response = self.client.post("/teams", json={"name": "Falcons", "client_request_id": self.key})
            self.assertEqual(response.status_code, 500)
        finally:
            event.remove(self.engine, "before_cursor_execute", fail)
        self.assertEqual(self.counts(), (0, 0, 0))
        self.create({"name": "Falcons", "client_request_id": self.key})
        self.assertEqual(self.counts(), (1, 1, 1))

    def race(self, second_name):
        first_reserved, second_attempted = threading.Event(), threading.Event()

        def before(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO team_creation_request") and connection.info.get("writer") == "second":
                second_attempted.set()

        def after(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO team_creation_request") and connection.info.get("writer") == "first":
                first_reserved.set()
                self.assertTrue(second_attempted.wait(5))

        event.listen(self.engine, "before_cursor_execute", before)
        event.listen(self.engine, "after_cursor_execute", after)
        try:
            def write(writer, name):
                with self.Session() as db:
                    db.connection().info["writer"] = writer
                    try:
                        membership = create_team(TeamCreate(name=name, client_request_id=self.key), db,
                                                 SimpleNamespace(id=self.users[0]))
                        return 201, membership.id
                    except HTTPException as error:
                        return error.status_code, None

            with ThreadPoolExecutor(max_workers=2) as executor:
                first = executor.submit(write, "first", "Falcons")
                self.assertTrue(first_reserved.wait(5))
                second = executor.submit(write, "second", second_name)
                return first.result(timeout=15), second.result(timeout=15)
        finally:
            event.remove(self.engine, "before_cursor_execute", before)
            event.remove(self.engine, "after_cursor_execute", after)

    def test_concurrent_same_key_returns_one_membership(self):
        first, second = self.race("Falcons")
        self.assertEqual(first, second)
        self.assertEqual(first[0], 201)
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_concurrent_mismatched_payload_conflicts(self):
        first, second = self.race("Other")
        self.assertEqual((first[0], second[0]), (201, 409))
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_removed_membership_keeps_tombstone_without_recreating_team(self):
        payload = {"name": "Falcons", "client_request_id": self.key}
        membership_id = self.create(payload)
        with self.Session() as db:
            db.delete(db.get(TeamMembership, membership_id))
            db.commit()
        self.assertEqual(self.client.post("/teams", json=payload).status_code, 409)
        self.assertEqual(self.counts(), (1, 0, 1))

    def test_deleted_team_keeps_request_tombstone(self):
        payload = {"name": "Falcons", "client_request_id": self.key}
        membership_id = self.create(payload)
        with self.Session() as db:
            db.delete(db.get(TeamMembership, membership_id).team)
            db.commit()
        self.assertEqual(self.client.post("/teams", json=payload).status_code, 409)
        self.assertEqual(self.counts(), (0, 0, 1))

    def test_replay_compares_original_payload_not_edited_team(self):
        payload = {"name": "Falcons", "client_request_id": self.key}
        membership_id = self.create(payload)
        with self.Session() as db:
            db.get(TeamMembership, membership_id).team.name = "Renamed"
            db.commit()
        response = self.client.post("/teams", json=payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["id"], membership_id)
        self.assertEqual(response.json()["team"]["name"], "Renamed")
        self.assertEqual(self.counts(), (1, 1, 1))

    def test_commit_failure_rolls_back_and_allows_same_key_retry(self):
        payload = TeamCreate(name="Falcons", client_request_id=self.key)
        with self.Session() as db:
            with patch.object(db, "commit", side_effect=RuntimeError("Synthetic commit failure")):
                with self.assertRaises(RuntimeError):
                    create_team(payload, db, SimpleNamespace(id=self.users[0]))
            self.assertFalse(db.in_transaction())
        self.assertEqual(self.counts(), (0, 0, 0))
        self.create(payload.model_dump())
        self.assertEqual(self.counts(), (1, 1, 1))


class TeamCreationMigrationTest(unittest.TestCase):
    def test_graph_postgresql_ddl_and_synthetic_sqlite_upgrade_downgrade(self):
        root = Path(__file__).resolve().parents[1]
        config = Config()
        config.set_main_option("script_location", str(root / "alembic"))
        self.assertEqual(ScriptDirectory.from_config(config).get_heads(), ["0022"])
        spec = importlib.util.spec_from_file_location("team_creation_migration", root / "alembic/versions/0019_team_creation_requests.py")
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual(migration.down_revision, "0018")
        output = io.StringIO()
        operations = Operations(MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output}))
        with patch.object(migration, "op", operations):
            migration.upgrade()
        for clause in ("PRIMARY KEY (created_by_id, client_request_id)", "ON DELETE SET NULL", "ON DELETE RESTRICT", "UNIQUE (membership_id)"):
            self.assertIn(clause, output.getvalue())
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE user (id INTEGER PRIMARY KEY)"))
            connection.execute(text("CREATE TABLE team_membership (id INTEGER PRIMARY KEY)"))
            connection.execute(text("INSERT INTO user VALUES (1)"))
            operations = Operations(MigrationContext.configure(connection))
            with patch.object(migration, "op", operations):
                migration.upgrade()
                columns = inspect(connection).get_columns("team_creation_request")
                self.assertEqual({column["name"] for column in columns}, set(TeamCreationRequest.__table__.columns.keys()))
                self.assertEqual(inspect(connection).get_pk_constraint("team_creation_request")["constrained_columns"], ["created_by_id", "client_request_id"])
                migration.downgrade()
            self.assertNotIn("team_creation_request", inspect(connection).get_table_names())
            self.assertEqual(connection.execute(text("SELECT id FROM user")).all(), [(1,)])
