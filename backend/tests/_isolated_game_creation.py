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

from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.api import deps
from app.api.v1.routes.games import create_game, router
from app.models import Base, Game, GameCreationRequest, Team, TeamMembership, User
from app.schemas.game import GameCreate


class GameCreationTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="aim-game-create-")
        self.addCleanup(directory.cleanup)
        self.engine = create_engine(f"sqlite:///{directory.name}/games.db", connect_args={"timeout": 10})
        self.addCleanup(self.engine.dispose)

        @event.listens_for(self.engine, "connect")
        def foreign_keys(connection, record):
            connection.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as db:
            db.add_all([User(email=f"game-{index}@example.com", hashed_password="unused") for index in range(2)])
            db.add_all([Team(name=f"Team {index}") for index in range(2)])
            db.flush()
            self.users = [user.id for user in db.query(User).order_by(User.id)]
            self.teams = [team.id for team in db.query(Team).order_by(Team.id)]
            db.add(TeamMembership(user_id=self.users[0], team_id=self.teams[0], role="coach"))
            db.commit()
        app = FastAPI()
        app.include_router(router)

        def get_db():
            with self.Session() as db:
                yield db

        app.dependency_overrides[deps.get_db_session] = get_db
        app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=self.users[0])
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.payload = {"matchup": "Falcons vs Owls", "scheduled_at": "2026-12-23T12:00:00", "client_request_id": str(uuid4())}
        self.url = f"/teams/{self.teams[0]}/games"

    def create(self, payload=None, user=0, team=0):
        with self.Session() as db:
            return create_game(self.teams[team], GameCreate(**(payload or self.payload)), db,
                               SimpleNamespace(), SimpleNamespace(id=self.users[user])).id

    def counts(self):
        with self.Session() as db:
            return tuple(db.query(model).count() for model in (Game, GameCreationRequest))

    def test_lost_response_replay_preserves_read_contract_and_links_once(self):
        with patch("app.api.v1.routes.games.link_uploads_to_game") as link:
            first = self.client.post(self.url, json=self.payload)
            retry = self.client.post(self.url, json={**self.payload, "location": None})
        self.assertEqual(first.status_code, 201)
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(first.json(), retry.json())
        self.assertEqual(set(first.json()), {"id", "matchup", "scheduled_at", "location", "home_team_id", "away_team_id", "primary_upload_id"})
        self.assertEqual(first.json()["home_team_id"], self.teams[0])
        self.assertEqual(link.call_count, 1)
        self.assertEqual(self.counts(), (1, 1))

    def test_uuid_normalization_and_validation(self):
        first = self.create({**self.payload, "client_request_id": self.payload["client_request_id"].upper()})
        self.assertEqual(first, self.create())
        for invalid in ("", "not-a-uuid", 123):
            self.assertEqual(self.client.post(self.url, json={**self.payload, "client_request_id": invalid}).status_code, 422)
        self.assertEqual(self.counts(), (1, 1))

    def test_changed_payload_conflicts_for_every_field(self):
        self.create()
        for field, value in (("matchup", "Other"), ("scheduled_at", "2026-12-24T12:00:00"), ("location", "Gym")):
            with self.subTest(field=field):
                self.assertEqual(self.client.post(self.url, json={**self.payload, field: value}).status_code, 409)
        self.assertEqual(self.counts(), (1, 1))

    def test_scope_includes_actor_and_team_and_distinct_keys(self):
        identities = {self.create(), self.create(user=1), self.create(team=1),
                      self.create({**self.payload, "client_request_id": str(uuid4())})}
        self.assertEqual(len(identities), 4)
        self.assertEqual(self.counts(), (4, 4))

    def test_legacy_omitted_and_null_keys_are_unconditional(self):
        payload = {key: value for key, value in self.payload.items() if key != "client_request_id"}
        for candidate in (payload, {**payload, "client_request_id": None}):
            self.create(candidate)
            self.create(candidate)
        self.assertEqual(self.counts(), (4, 0))

    def test_nonmember_cannot_replay_or_reserve(self):
        self.create()
        with self.Session() as db:
            db.query(TeamMembership).delete()
            db.commit()
        self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 403)
        self.assertEqual(self.counts(), (1, 1))

    def test_deleted_game_leaves_tombstone(self):
        game_id = self.create()
        with self.Session() as db:
            db.delete(db.get(Game, game_id))
            db.commit()
            self.assertIsNone(db.query(GameCreationRequest).one().game_id)
        response = self.client.post(self.url, json=self.payload)
        self.assertEqual(response.status_code, 409)
        self.assertIn("new client_request_id", response.json()["detail"])
        self.assertEqual(self.counts(), (0, 1))

    def test_fingerprint_compares_original_payload_not_edited_game(self):
        game_id = self.create()
        with self.Session() as db:
            db.get(Game, game_id).matchup = "Renamed"
            db.commit()
        response = self.client.post(self.url, json=self.payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["id"], game_id)
        self.assertEqual(response.json()["matchup"], "Renamed")

    def test_game_insert_failure_rolls_back_reservation(self):
        def fail(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO game ("):
                raise RuntimeError("Synthetic insert failure")

        event.listen(self.engine, "before_cursor_execute", fail)
        try:
            self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 500)
        finally:
            event.remove(self.engine, "before_cursor_execute", fail)
        self.assertEqual(self.counts(), (0, 0))
        self.create()
        self.assertEqual(self.counts(), (1, 1))

    def test_commit_failure_rolls_back_and_retry_succeeds(self):
        with self.Session() as db:
            with patch.object(db, "commit", side_effect=RuntimeError("Synthetic commit failure")):
                with self.assertRaises(RuntimeError):
                    create_game(self.teams[0], GameCreate(**self.payload), db,
                                SimpleNamespace(), SimpleNamespace(id=self.users[0]))
            self.assertFalse(db.in_transaction())
        self.assertEqual(self.counts(), (0, 0))
        self.create()
        self.assertEqual(self.counts(), (1, 1))

    def test_postcommit_upload_matching_failure_does_not_duplicate_retry(self):
        with patch("app.api.v1.routes.games.link_uploads_to_game", side_effect=RuntimeError("Synthetic matching failure")):
            self.assertEqual(self.client.post(self.url, json=self.payload).status_code, 500)
        self.assertEqual(self.counts(), (1, 1))
        with self.Session() as db:
            game_id = db.query(Game).one().id
        response = self.client.post(self.url, json=self.payload)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["id"], game_id)
        self.assertEqual(self.counts(), (1, 1))

    def test_unrelated_reservation_integrity_error_is_not_replay(self):
        with self.Session() as db:
            with self.assertRaises(IntegrityError):
                create_game(self.teams[0], GameCreate(**self.payload), db,
                            SimpleNamespace(), SimpleNamespace(id=-1))
        self.assertEqual(self.counts(), (0, 0))

    def race(self, second_matchup):
        first_reserved, second_attempted = threading.Event(), threading.Event()

        def before(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO game_creation_request") and connection.info.get("writer") == "second":
                second_attempted.set()

        def after(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO game_creation_request") and connection.info.get("writer") == "first":
                first_reserved.set()
                self.assertTrue(second_attempted.wait(5))

        event.listen(self.engine, "before_cursor_execute", before)
        event.listen(self.engine, "after_cursor_execute", after)
        try:
            def write(writer, matchup):
                with self.Session() as db:
                    db.connection().info["writer"] = writer
                    try:
                        game = create_game(self.teams[0], GameCreate(**{**self.payload, "matchup": matchup}), db,
                                           SimpleNamespace(), SimpleNamespace(id=self.users[0]))
                        return 201, game.id
                    except HTTPException as error:
                        return error.status_code, None

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(write, "first", self.payload["matchup"])
                self.assertTrue(first_reserved.wait(5))
                second = pool.submit(write, "second", second_matchup)
                return first.result(15), second.result(15)
        finally:
            event.remove(self.engine, "before_cursor_execute", before)
            event.remove(self.engine, "after_cursor_execute", after)

    def test_concurrent_matching_key_returns_one_game(self):
        first, second = self.race(self.payload["matchup"])
        self.assertEqual(first, second)
        self.assertEqual(first[0], 201)
        self.assertEqual(self.counts(), (1, 1))

    def test_concurrent_mismatch_returns_conflict(self):
        first, second = self.race("Different")
        self.assertEqual((first[0], second[0]), (201, 409))
        self.assertEqual(self.counts(), (1, 1))


class GameCreationMigrationTest(unittest.TestCase):
    def test_postgresql_ddl_and_synthetic_sqlite_roundtrip(self):
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("game_creation_migration", root / "alembic/versions/0020_game_creation_requests.py")
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        self.assertEqual((migration.revision, migration.down_revision), ("0020", "0019"))
        output = io.StringIO()
        operations = Operations(MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output}))
        with patch.object(migration, "op", operations):
            migration.upgrade()
        for clause in ("PRIMARY KEY (created_by_id, team_id, client_request_id)", "UNIQUE (game_id)",
                       "FOREIGN KEY(created_by_id) REFERENCES \"user\" (id) ON DELETE RESTRICT",
                       "FOREIGN KEY(team_id) REFERENCES team (id) ON DELETE RESTRICT",
                       "FOREIGN KEY(game_id) REFERENCES game (id) ON DELETE SET NULL"):
            self.assertIn(clause, output.getvalue())
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        with engine.begin() as connection:
            connection.execute(text("PRAGMA foreign_keys=ON"))
            for table in ("user", "team", "game"):
                connection.execute(text(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)"))
                connection.execute(text(f"INSERT INTO {table} VALUES (1)"))
            operations = Operations(MigrationContext.configure(connection))
            with patch.object(migration, "op", operations):
                migration.upgrade()
                columns = inspect(connection).get_columns("game_creation_request")
                self.assertEqual({column["name"] for column in columns}, set(GameCreationRequest.__table__.columns.keys()))
                self.assertEqual(inspect(connection).get_pk_constraint("game_creation_request")["constrained_columns"], ["created_by_id", "team_id", "client_request_id"])
                connection.execute(text("INSERT INTO game_creation_request VALUES (1, 1, 'synthetic-key', 'synthetic-fingerprint', 1)"))
                connection.execute(text("DELETE FROM game WHERE id=1"))
                self.assertIsNone(connection.execute(text("SELECT game_id FROM game_creation_request")).scalar())
                migration.downgrade()
            self.assertNotIn("game_creation_request", inspect(connection).get_table_names())
            self.assertEqual(connection.execute(text("SELECT id FROM team")).all(), [(1,)])
