import os
import unittest
from datetime import datetime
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
from app.api.v1.routes import stats
from app.core.security import create_access_token
from app.models import Base, Game, Player, Possession, Team, TeamMembership, User


class LegacyStatsTest(unittest.TestCase):
    def setUp(self):
        guard = patch("socket.socket.connect", side_effect=AssertionError("Network forbidden"))
        guard.start()
        self.addCleanup(guard.stop)
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.addCleanup(self.db.close)
        self.user = User(email="member@example.com", hashed_password="unused")
        self.outsider = User(email="outsider@example.com", hashed_password="unused")
        self.team = Team(name="Home")
        self.opponent = Team(name="Away")
        self.db.add_all([self.user, self.outsider, self.team, self.opponent])
        self.db.flush()
        self.db.add(TeamMembership(user_id=self.user.id, team_id=self.team.id, role="member"))
        self.game = Game(matchup="Home vs Away", scheduled_at=datetime(2026, 1, 1),
                         home_team_id=self.team.id, away_team_id=self.opponent.id)
        self.foreign_game = Game(matchup="Private latest game", scheduled_at=datetime(2026, 2, 1),
                                 home_team_id=self.opponent.id)
        self.player = Player(name="Home player", jersey_number="1", team_id=self.team.id)
        self.foreign_player = Player(name="Private player", jersey_number="2", team_id=self.opponent.id)
        self.db.add_all([self.game, self.foreign_game, self.player, self.foreign_player])
        self.db.commit()
        app = FastAPI()
        app.include_router(stats.router, prefix="/api/v1")
        app.dependency_overrides[deps.get_db_session] = lambda: self.db
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.headers = {"Authorization": f"Bearer {create_access_token(str(self.user.id))}"}
        self.url = f"/api/v1/stats/game?team_id={self.team.id}"

    def event(self, **overrides):
        values = dict(game_id=self.game.id, player_id=self.player.id, label="Event", source="manual",
                      review_status="confirmed")
        values.update(overrides)
        event = Possession(**values)
        self.db.add(event)
        self.db.commit()
        return event

    def get(self, url=None, headers=None):
        return self.client.get(url or self.url, headers=self.headers if headers is None else headers)

    def test_missing_team_is_validation_error(self):
        self.assertEqual(self.get("/api/v1/stats/game").status_code, 422)

    def test_authentication_and_team_membership_required(self):
        self.assertIn(self.get(headers={}).status_code, (401, 403))
        outsider = {"Authorization": f"Bearer {create_access_token(str(self.outsider.id))}"}
        self.assertEqual(self.get(headers=outsider).status_code, 403)
        self.assertEqual(self.get(f"/api/v1/stats/game?team_id={self.opponent.id}").status_code, 403)

    def test_latest_selection_and_matchup_cannot_expose_foreign_game(self):
        response = self.get()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["matchup"], self.game.matchup)
        self.assertEqual(self.get(self.url + "&matchup=Private%20latest%20game").status_code, 404)

    def test_empty_game_has_no_invented_rates_or_possession_share(self):
        data = self.get().json()
        self.assertEqual(data["summary"], {"offensive_rating": None, "effective_fg": None, "turnover_rate": None})
        self.assertEqual(data["possession"], [])
        self.assertEqual(data["insights"], [])
        self.assertEqual(data["recorded_event_count"], 0)
        self.assertEqual(data["recorded_shot_attempts"], 0)

    def test_rates_use_recorded_confirmed_team_shots_not_constants(self):
        self.event(shot_made=True, shot_value=3)
        self.event(shot_made=False, shot_value=2)
        self.event(shot_made=True, shot_value=2)
        self.event(label="Turnover")
        self.event(player_id=self.foreign_player.id, shot_made=True, shot_value=3)
        self.event(review_status="pending", shot_made=True, shot_value=3)
        self.event(review_status="rejected", shot_made=True, shot_value=3)
        data = self.get().json()
        self.assertEqual(data["scope"], "recorded_confirmed_events")
        self.assertEqual(data["team_id"], self.team.id)
        self.assertEqual(data["game_id"], self.game.id)
        self.assertEqual(data["recorded_event_count"], 4)
        self.assertEqual(data["recorded_shot_attempts"], 3)
        self.assertEqual(data["summary"]["effective_fg"], 83.3)
        self.assertIsNone(data["summary"]["offensive_rating"])
        self.assertIsNone(data["summary"]["turnover_rate"])
        self.assertNotIn("Private player", str(data))
        self.assertEqual(data["insights"][0]["label"], "Recorded events")

    def test_observed_all_misses_is_zero_not_unknown(self):
        self.event(shot_made=False, shot_value=2)
        self.assertEqual(self.get().json()["summary"]["effective_fg"], 0.0)

    def test_same_name_players_keep_separate_recorded_event_insights(self):
        teammate = Player(name=self.player.name, jersey_number="12", team_id=self.team.id)
        self.db.add(teammate)
        self.db.commit()
        self.foreign_player.name = self.player.name
        self.db.commit()
        self.event()
        self.event()
        self.event(player_id=teammate.id)
        self.event(player_id=self.foreign_player.id)
        self.event(player_id=teammate.id, review_status="rejected")
        data = self.get().json()
        self.assertEqual(data["recorded_event_count"], 3)
        self.assertEqual(len(data["insights"]), 2)
        first, second = data["insights"]
        self.assertEqual((first["player_id"], second["player_id"]), (self.player.id, teammate.id))
        self.assertEqual((first["jersey_number"], second["jersey_number"]), ("1", "12"))
        self.assertEqual((first["player"], second["player"]), (self.player.name, self.player.name))
        self.assertIn("2 recorded confirmed events", first["detail"])
        self.assertIn("1 recorded confirmed events", second["detail"])

    def test_unknown_point_value_prevents_partial_efg(self):
        self.event(shot_made=True, shot_value=None)
        self.event(shot_made=False, shot_value=2)
        data = self.get().json()
        self.assertIsNone(data["summary"]["effective_fg"])
        self.assertEqual(data["recorded_shot_attempts"], 2)

    def test_away_participation_and_empty_team_game_list(self):
        self.game.home_team_id = self.opponent.id
        self.game.away_team_id = self.team.id
        self.db.commit()
        self.assertEqual(self.get().json()["game_id"], self.game.id)
        self.game.away_team_id = None
        self.db.commit()
        self.assertEqual(self.get().status_code, 404)


if __name__ == "__main__":
    unittest.main()
