import os
import unittest
from datetime import datetime
from types import SimpleNamespace

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import games
from app.models import Base, Game, GameUpload, Player, Possession, Team


class GameBoundariesTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.addCleanup(self.db.close)
        self.team = Team(name="Home")
        self.opponent = Team(name="Away")
        self.db.add_all([self.team, self.opponent])
        self.db.flush()
        self.game = Game(matchup="Home vs Away", scheduled_at=datetime(2026, 1, 1),
                         home_team_id=self.team.id, away_team_id=self.opponent.id)
        self.player = Player(name="Home player", jersey_number="1", team_id=self.team.id)
        self.foreign = Player(name="Away player", jersey_number="2", team_id=self.opponent.id)
        self.db.add_all([self.game, self.player, self.foreign])
        self.db.commit()
        app = FastAPI()
        app.include_router(games.router, prefix="/api/v1")
        app.dependency_overrides[deps.get_db_session] = lambda: self.db
        app.dependency_overrides[deps.require_team_membership] = lambda: SimpleNamespace(role="coach")
        app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=None)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.base = f"/api/v1/teams/{self.team.id}/games"

    def upload(self, team_id):
        upload = GameUpload(team_id=team_id, game_id=self.game.id, title="Film",
                            storage_url="r2://test/film.mp4")
        self.db.add(upload)
        self.db.commit()
        return upload

    def possession(self, player_id):
        possession = Possession(game_id=self.game.id, player_id=player_id, label="Original", source="manual")
        self.db.add(possession)
        self.db.commit()
        return possession

    def test_game_detail_and_list_select_only_requesting_teams_film(self):
        away = self.upload(self.opponent.id)
        home = self.upload(self.team.id)
        self.assertEqual(self.client.get(f"{self.base}/{self.game.id}").json()["primary_upload_id"], home.id)
        self.assertEqual(self.client.get(self.base).json()[0]["primary_upload_id"], home.id)
        away_url = f"/api/v1/teams/{self.opponent.id}/games/{self.game.id}"
        self.assertEqual(self.client.get(away_url).json()["primary_upload_id"], away.id)

    def test_foreign_only_film_is_not_returned(self):
        self.upload(self.opponent.id)
        self.assertIsNone(self.client.get(f"{self.base}/{self.game.id}").json()["primary_upload_id"])

    def test_multiple_own_uploads_select_stable_oldest_id(self):
        first = self.upload(self.team.id)
        self.upload(self.team.id)
        self.assertEqual(self.client.get(f"{self.base}/{self.game.id}").json()["primary_upload_id"], first.id)

    def test_patch_rejects_foreign_and_missing_player_without_changes(self):
        possession = self.possession(self.player.id)
        for player_id in (self.foreign.id, 99999):
            with self.subTest(player_id=player_id):
                response = self.client.patch(f"{self.base}/{self.game.id}/possessions/{possession.id}",
                                             json={"player_id": player_id, "label": "Changed"})
                self.assertEqual(response.status_code, 400, response.text)
                self.db.refresh(possession)
                self.assertEqual(possession.player_id, self.player.id)
                self.assertEqual(possession.label, "Original")

    def test_patch_rejects_clearing_player_without_losing_stat(self):
        possession = self.possession(self.player.id)
        response = self.client.patch(f"{self.base}/{self.game.id}/possessions/{possession.id}",
                                     json={"player_id": None})
        self.assertEqual(response.status_code, 400, response.text)
        self.db.refresh(possession)
        self.assertEqual(possession.player_id, self.player.id)

    def test_patch_can_reassign_own_player_and_edit_without_reassignment(self):
        second = Player(name="Second home player", jersey_number="3", team_id=self.team.id)
        self.db.add(second)
        self.db.commit()
        possession = self.possession(self.player.id)
        url = f"{self.base}/{self.game.id}/possessions/{possession.id}"
        self.assertEqual(self.client.patch(url, json={"player_id": second.id}).status_code, 200)
        response = self.client.patch(url, json={"label": "Corrected"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["player_id"], second.id)

    def test_unrelated_possession_edits_preserve_missing_and_unsupported_values(self):
        for value in (None, 0, 1, 4):
            with self.subTest(value=value):
                possession = self.possession(self.player.id)
                possession.shot_value = value
                possession.shot_made = True
                possession.shot_zone = "paint"
                self.db.commit()
                url = f"{self.base}/{self.game.id}/possessions/{possession.id}"
                for payload in ({"outcome": "Notes only"}, {"shot_made": False}, {"review_status": "confirmed"}):
                    response = self.client.patch(url, json=payload)
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual(response.json()["shot_value"], value)
                    self.db.refresh(possession)
                    self.assertEqual(possession.shot_value, value)

    def test_deliberate_possession_value_choice_replaces_unknown(self):
        possession = self.possession(self.player.id)
        url = f"{self.base}/{self.game.id}/possessions/{possession.id}"
        for value in (3, 2):
            response = self.client.patch(url, json={"shot_value": value})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["shot_value"], value)

    def test_patch_rejects_null_label_without_changing_record(self):
        possession = self.possession(self.player.id)
        response = self.client.patch(
            f"{self.base}/{self.game.id}/possessions/{possession.id}",
            json={"label": None, "outcome": "Must not persist"},
        )
        self.assertEqual(response.status_code, 422, response.text)
        self.db.refresh(possession)
        self.assertEqual(possession.label, "Original")
        self.assertIsNone(possession.outcome)

    def test_patch_cannot_hide_shot_by_clearing_zone(self):
        possession = self.possession(self.player.id)
        possession.shot_made = True
        possession.shot_zone = "paint"
        possession.shot_value = 2
        self.db.commit()
        url = f"{self.base}/{self.game.id}/possessions/{possession.id}"
        response = self.client.patch(url, json={"shot_zone": None, "label": "Changed"})
        self.assertEqual(response.status_code, 422, response.text)
        self.db.refresh(possession)
        self.assertEqual((possession.shot_zone, possession.label), ("paint", "Original"))
        response = self.client.patch(url, json={"shot_made": None, "shot_zone": None})
        self.assertEqual(response.status_code, 200, response.text)

    def test_patch_converting_non_shot_requires_zone_but_allows_atomic_correction(self):
        possession = self.possession(self.player.id)
        url = f"{self.base}/{self.game.id}/possessions/{possession.id}"
        response = self.client.patch(url, json={"shot_made": True})
        self.assertEqual(response.status_code, 422, response.text)
        self.db.refresh(possession)
        self.assertIsNone(possession.shot_made)
        response = self.client.patch(url, json={"shot_made": True, "shot_zone": "paint", "shot_value": 2})
        self.assertEqual(response.status_code, 200, response.text)

    def test_note_only_patch_preserves_legacy_shot_without_zone(self):
        possession = self.possession(self.player.id)
        possession.shot_made = True
        self.db.commit()
        response = self.client.patch(
            f"{self.base}/{self.game.id}/possessions/{possession.id}", json={"label": "Reviewed"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsNone(response.json()["shot_zone"])

    def test_delete_cannot_remove_opponents_or_unassigned_stat(self):
        foreign = self.possession(self.foreign.id)
        unassigned = self.possession(None)
        for possession in (foreign, unassigned):
            response = self.client.delete(f"{self.base}/{self.game.id}/possessions/{possession.id}")
            self.assertEqual(response.status_code, 404, response.text)
            self.assertIsNotNone(self.db.get(Possession, possession.id))

    def test_delete_own_stat_and_preserve_opponent(self):
        own = self.possession(self.player.id)
        foreign = self.possession(self.foreign.id)
        response = self.client.delete(f"{self.base}/{self.game.id}/possessions/{own.id}")
        self.assertEqual(response.status_code, 204, response.text)
        self.assertIsNotNone(self.db.get(Possession, foreign.id))


if __name__ == "__main__":
    unittest.main()
