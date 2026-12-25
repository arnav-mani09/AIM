"""Deterministic two-session roster races on a temporary offline database."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.api.v1.routes import players
from app.models import Base, Game, Player, Possession, Team, User
from app.schemas.player import PlayerCreate, PlayerUpdate
from app.services.ingestion import StatsIngestionService


class RosterConcurrencyTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="aim-roster-race-")
        self.addCleanup(directory.cleanup)
        self.engine = create_engine(f"sqlite:///{directory.name}/roster.db", connect_args={"timeout": 5})
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as db:
            team = Team(name="Unchanged team")
            user = User(email="csv-coach@example.com", hashed_password="unused")
            db.add_all([team, user])
            db.flush()
            first = Player(team_id=team.id, name="Existing A", jersey_number="10")
            second = Player(team_id=team.id, name="Existing B", jersey_number="11")
            db.add_all([first, second])
            db.commit()
            self.team_id, self.first_id, self.second_id = team.id, first.id, second.id
            self.user_id = user.id
        network = patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden"))
        network.start()
        self.addCleanup(network.stop)

    def write(self, role, operation, name):
        with self.Session() as db:
            db.connection().info["roster_writer"] = role
            try:
                if operation == "create":
                    player = players.create_player(self.team_id, PlayerCreate(name=name, jersey_number="99"), db, True)
                elif operation == "import":
                    game = StatsIngestionService(db).ingest_possession_csv(
                        f"player,jersey,label\n{name},99,Rebound\n", "CSV game", datetime(2026, 12, 24),
                        team_id=self.team_id, user_id=self.user_id,
                    )
                    possession = db.query(Possession).filter_by(game_id=game.id).one()
                    player = db.get(Player, possession.player_id)
                else:
                    player_id = self.first_id if role == "first" else self.second_id
                    player = players.update_player(self.team_id, player_id,
                                                   PlayerUpdate(name=name, jersey_number="99"), db, True)
                return {"status": 200, "id": player.id, "name": player.name}
            except HTTPException as error:
                return {"status": error.status_code}

    def race(self, first_operation, second_operation, *, identical=False):
        first_checked = threading.Event()
        second_reached = threading.Event()

        def before(connection, cursor, statement, parameters, context, executemany):
            if (connection.info.get("roster_writer") == "second"
                    and statement.startswith("UPDATE team SET name=team.name")):
                second_reached.set()

        def after(connection, cursor, statement, parameters, context, executemany):
            condition = statement.partition("WHERE")[2]
            if "player.jersey_number =" not in condition or "player.name =" in condition:
                return
            if connection.info.get("roster_writer") == "second":
                second_reached.set()
            elif not first_checked.is_set():
                first_checked.set()
                self.assertTrue(second_reached.wait(5), "Second session never reached the write boundary")

        for name, callback in (("before_cursor_execute", before), ("after_cursor_execute", after)):
            event.listen(self.engine, name, callback)
            self.addCleanup(event.remove, self.engine, name, callback)
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(self.write, "first", first_operation, "First")
            self.assertTrue(first_checked.wait(5), "First session never checked the jersey")
            second = executor.submit(self.write, "second", second_operation, "First" if identical else "Second")
            first_result, second_result = first.result(timeout=10), second.result(timeout=10)
        self.assertEqual(first_result["status"], 200)
        if identical:
            self.assertEqual(first_result, second_result)
        else:
            self.assertEqual(second_result["status"], 409)
        with self.Session() as db:
            self.assertEqual(db.query(Player).filter_by(team_id=self.team_id, jersey_number="99").count(), 1)
            self.assertEqual(db.get(Team, self.team_id).name, "Unchanged team")
            expected_imports = int(first_operation == "import")
            if identical:
                expected_imports += int(second_operation == "import")
            self.assertEqual(db.query(Game).count(), expected_imports)
            self.assertEqual(db.query(Possession).count(), expected_imports)

    def test_concurrent_creates_cannot_claim_the_same_jersey(self):
        self.race("create", "create")

    def test_concurrent_edits_cannot_claim_the_same_jersey(self):
        self.race("update", "update")

    def test_create_serializes_against_edit(self):
        self.race("create", "update")

    def test_edit_serializes_against_create(self):
        self.race("update", "create")

    def test_concurrent_exact_creates_return_the_same_player(self):
        self.race("create", "create", identical=True)

    def test_import_serializes_against_create(self):
        self.race("import", "create")

    def test_create_serializes_against_import(self):
        self.race("create", "import")

    def test_import_serializes_against_edit(self):
        self.race("import", "update")

    def test_edit_serializes_against_import(self):
        self.race("update", "import")

    def test_conflicting_imports_cannot_claim_the_same_jersey(self):
        self.race("import", "import")

    def test_matching_imports_reuse_the_same_player(self):
        self.race("import", "import", identical=True)

    def test_import_reuses_matching_player_after_cached_roster_rename(self):
        with self.Session() as first:
            cached = first.get(Player, self.first_id)
            with self.Session() as second:
                second.get(Player, self.first_id).name = "Renamed"
                second.commit()
            game = StatsIngestionService(first).ingest_possession_csv(
                "player,jersey,label\nRenamed,10,Rebound\n", "CSV game", datetime(2026, 12, 24),
                team_id=self.team_id, user_id=self.user_id,
            )
            possession = first.query(Possession).filter_by(game_id=game.id).one()
            self.assertEqual(possession.player_id, cached.id)
            self.assertEqual(cached.name, "Renamed")

    def test_import_rejects_previously_cached_name_after_roster_rename(self):
        with self.Session() as first:
            cached = first.get(Player, self.first_id)
            with self.Session() as second:
                second.get(Player, self.first_id).name = "Renamed"
                second.commit()
            with self.assertRaises(HTTPException) as raised:
                StatsIngestionService(first).ingest_possession_csv(
                    "player,jersey,label\nExisting A,10,Rebound\n", "CSV game", datetime(2026, 12, 24),
                    team_id=self.team_id, user_id=self.user_id,
                )
            self.assertEqual(raised.exception.status_code, 409)
            self.assertEqual(cached.name, "Renamed")
            self.assertEqual(first.query(Game).count(), 0)
            self.assertEqual(first.query(Possession).count(), 0)

    def test_exact_create_reloads_previously_cached_player_state(self):
        with self.Session() as first:
            cached = first.get(Player, self.first_id)
            with self.Session() as second:
                second.get(Player, self.first_id).name = "Renamed"
                second.commit()
            result = players.create_player(self.team_id, PlayerCreate(name="Renamed", jersey_number="10"), first, True)
            self.assertEqual(result.id, cached.id)
            self.assertEqual(result.name, "Renamed")

    def test_missing_team_cannot_receive_an_orphan_player(self):
        with self.Session() as db:
            with self.assertRaises(HTTPException) as raised:
                players.create_player(99999, PlayerCreate(name="Orphan", jersey_number="99"), db, True)
            self.assertEqual(raised.exception.status_code, 404)
        with self.Session() as db:
            self.assertEqual(db.query(Player).count(), 2)


if __name__ == "__main__":
    unittest.main()
