import os
import unittest
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import ingestion
from app.core.security import create_access_token
from app.models import Base, Game, GameUpload, Player, Possession, Team, TeamMembership, User


class IngestionTest(unittest.TestCase):
    def setUp(self):
        network = patch("socket.socket.connect", side_effect=AssertionError("Network forbidden"))
        network.start()
        self.addCleanup(network.stop)
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.addCleanup(self.db.close)
        self.users = {role: User(email=f"{role}@example.com", hashed_password="unused")
                      for role in ("coach", "member", "outsider", "owner")}
        self.db.add_all(self.users.values())
        self.db.flush()
        self.team = Team(name="Home", created_by_id=self.users["owner"].id)
        self.other = Team(name="Other")
        self.db.add_all([self.team, self.other])
        self.db.flush()
        for role in ("coach", "member", "owner"):
            self.db.add(TeamMembership(team_id=self.team.id, user_id=self.users[role].id,
                                       role="coach" if role == "coach" else "member"))
        self.db.commit()
        app = FastAPI()
        app.include_router(ingestion.router, prefix="/api/v1")
        app.dependency_overrides[deps.get_db_session] = lambda: self.db
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.url = f"/api/v1/ingest/possessions?team_id={self.team.id}"
        self.csv = b"player,jersey,team,label,outcome,start_second,end_second\nAlex,01,Home,Shot,Made,12,16\n"

    def post(self, content=None, role="coach", filename="game.csv", url=None):
        headers = {} if role is None else {"Authorization": f"Bearer {create_access_token(str(self.users[role].id))}"}
        return self.client.post(url or self.url, headers=headers,
                                data={"matchup": "Home vs Central", "scheduled_at": "2026-01-01T00:00:00"},
                                files={"file": (filename, self.csv if content is None else content, "text/csv")})

    def counts(self):
        return tuple(self.db.query(model).count() for model in (Game, Player, Possession, Team))

    def test_requires_team_context_authentication_and_roster_permission(self):
        before = self.counts()
        for role, expected in ((None, (401, 403)), ("outsider", (403,)), ("member", (403,))):
            self.assertIn(self.post(role=role).status_code, expected)
        self.assertEqual(self.post(url="/api/v1/ingest/possessions").status_code, 422)
        self.assertEqual(self.counts(), before)

    def test_filename_cannot_write_files_or_choose_a_server_path(self):
        with patch("pathlib.Path.write_bytes", side_effect=AssertionError("No filename writes")):
            response = self.post(filename="../../aim-ingestion-traversal.csv")
        self.assertEqual(response.status_code, 200, response.text)

    def test_import_is_owned_and_links_only_owned_film(self):
        own = GameUpload(team_id=self.team.id, title="Home vs Central", storage_url="r2://test/home.mp4")
        foreign = GameUpload(team_id=self.other.id, title="Home vs Central", storage_url="r2://test/other.mp4")
        self.db.add_all([own, foreign])
        self.db.commit()
        response = self.post()
        self.assertEqual(response.status_code, 200, response.text)
        game = self.db.get(Game, response.json()["game_id"])
        self.assertEqual(game.home_team_id, self.team.id)
        player = self.db.query(Player).one()
        self.assertEqual(player.team_id, self.team.id)
        self.assertEqual(player.jersey_number, "01")
        event = self.db.query(Possession).one()
        self.assertEqual(event.team_id, self.team.id)
        self.assertEqual(event.created_by_id, self.users["coach"].id)
        self.assertEqual(event.source, "csv")
        self.assertEqual((event.video_start_second, event.video_end_second), (12, 16))
        self.db.refresh(own)
        self.db.refresh(foreign)
        self.assertEqual(own.game_id, game.id)
        self.assertIsNone(foreign.game_id)

    def test_foreign_identical_player_is_not_reused(self):
        foreign = Player(name="Alex", jersey_number="01", team_id=self.other.id)
        self.db.add(foreign)
        self.db.commit()
        response = self.post()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotEqual(self.db.query(Possession).one().player_id, foreign.id)
        self.assertEqual(self.db.query(Player).count(), 2)

    def test_exact_own_player_is_reused(self):
        player = Player(name="Alex", jersey_number="01", team_id=self.team.id)
        self.db.add(player)
        self.db.commit()
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.db.query(Player).count(), 1)
        self.assertEqual(self.db.query(Possession).one().player_id, player.id)

    def test_owner_can_import_and_team_column_is_optional(self):
        response = self.post(b"player,jersey,label\nAlex,01,Rebound\n", role="owner")
        self.assertEqual(response.status_code, 200, response.text)

    def test_foreign_team_row_is_rejected_without_any_created_data(self):
        before = self.counts()
        response = self.post(self.csv.replace(b",Home,", b",Other,"))
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.counts(), before)

    def test_roster_conflict_rolls_back_prior_rows_and_game(self):
        self.db.add(Player(name="Existing", jersey_number="12", team_id=self.team.id))
        self.db.commit()
        before = self.counts()
        response = self.post(self.csv + b"Different,12,Home,Shot,Made,20,24\n")
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.counts(), before)

    def test_duplicate_new_jersey_conflict_is_atomic_with_autoflush_disabled(self):
        before = self.counts()
        response = self.post(self.csv + b"Different,01,Home,Shot,Made,20,24\n")
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.counts(), before)

    def test_invalid_headers_rows_encoding_and_empty_input_are_safe_422(self):
        invalid = [b"", b"player,jersey,label\n", b"player,label\nAlex,Shot\n",
                   b"player,jersey,label,label\nAlex,1,Shot,Shot\n", b"player,jersey,label\nAlex,1,Shot,extra\n",
                   b"player,jersey,label\nAlex,1\n", b"player,jersey,label\n,1,Shot\n", b"\xff\xfe",
                   b'player,jersey,label\nAlex,1,"unterminated\n']
        before = self.counts()
        for content in invalid:
            with self.subTest(content=content):
                response = self.post(content)
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(self.counts(), before)

    def test_bad_times_fail_atomically_instead_of_silently_dropping_or_truncating(self):
        before = self.counts()
        for start, end in (("NaN", "16"), ("-1", "16"), ("12.5", "16"), ("17", "16"), ("12", "12")):
            with self.subTest(start=start, end=end):
                content = self.csv.replace(b",12,16", f",{start},{end}".encode())
                response = self.post(content)
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(self.counts(), before)

    def test_size_and_row_limits_are_enforced_before_persistence(self):
        before = self.counts()
        with patch.object(ingestion, "MAX_CSV_BYTES", 20):
            response = self.post()
        self.assertEqual(response.status_code, 413, response.text)
        with patch("app.services.ingestion.MAX_CSV_ROWS", 1):
            response = self.post(self.csv + b"Alex,01,Home,Shot,Made,20,24\n")
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.counts(), before)


if __name__ == "__main__":
    unittest.main()
