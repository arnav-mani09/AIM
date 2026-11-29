import os
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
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
from app.api.v1.routes import film, games
from app.models import Base, Game, GameUpload, Team
from app.services.game_matching import find_game_for_upload, link_uploads_to_game


class GameMatchingTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.addCleanup(self.db.close)
        self.team = Team(name="Valley")
        self.other = Team(name="Other")
        self.db.add_all([self.team, self.other])
        self.db.commit()
        app = FastAPI()
        app.include_router(film.router, prefix="/api/v1")
        app.include_router(games.router, prefix="/api/v1")
        app.dependency_overrides[deps.get_db_session] = lambda: self.db
        app.dependency_overrides[deps.require_team_membership] = lambda: object()
        app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=None)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.base_url = f"/api/v1/teams/{self.team.id}"
        self.create_storage = self.mock(patch.object(film.storage, "create_multipart_upload", return_value="multipart"))
        self.storage_url = self.mock(patch.object(film.storage, "to_storage_url", side_effect=lambda key: f"r2://test/{key}"))
        self.launch = self.mock(patch.object(film, "launch_import"))
        self.process = self.mock(patch.object(film, "_process_upload_async"))
        self.mock(patch.object(film, "check_import_available", side_effect=lambda value: value))
        self.mock(patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden")))

    def mock(self, patcher):
        mocked = patcher.start()
        self.addCleanup(patcher.stop)
        return mocked

    def game(self, *, home=None, away=None, matchup="Valley vs Central", days=0):
        game = Game(matchup=matchup, scheduled_at=datetime(2026, 1, 1) + timedelta(days=days),
                    home_team_id=home, away_team_id=away)
        self.db.add(game)
        self.db.commit()
        return game

    def upload(self, *, team_id=None, title="Valley vs Central", game_id=None):
        upload = GameUpload(team_id=team_id or self.team.id, title=title,
                            storage_url="r2://test/film.mp4", game_id=game_id)
        self.db.add(upload)
        self.db.commit()
        return upload

    def start(self, **overrides):
        payload = dict(title="Valley vs Central", filename="film.mp4", content_type="video/mp4", size_bytes=100)
        payload.update(overrides)
        return self.client.post(f"{self.base_url}/film/uploads", json=payload)

    def match(self, title="Valley vs Central", notes=None):
        return find_game_for_upload(self.db, title, notes, team_id=self.team.id)

    def test_service_matches_home_and_away_teams(self):
        for side in ("home", "away"):
            with self.subTest(side=side):
                game = self.game(**{side: self.team.id})
                self.assertIs(self.match(), game)
                self.db.delete(game)
                self.db.commit()

    def test_service_ignores_foreign_and_legacy_games(self):
        self.game(home=self.other.id)
        self.game()
        self.assertIsNone(self.match())

    def test_service_abstains_on_repeated_matchup(self):
        self.game(home=self.team.id)
        self.game(away=self.team.id, matchup="VALLEY - vs. CENTRAL", days=10)
        self.assertIsNone(self.match())

    def test_service_unrelated_empty_and_partial_titles_do_not_match(self):
        self.game(home=self.team.id)
        for title in ("Practice", "", "Valley vs Centrally"):
            with self.subTest(title=title):
                self.assertIsNone(self.match(title))

    def test_service_normalizes_title_and_notes(self):
        game = self.game(home=self.team.id)
        self.assertIs(self.match("Full game", "VALLEY - vs. CENTRAL! first half"), game)

    def test_service_abstains_when_text_matches_multiple_games(self):
        self.game(home=self.team.id)
        self.game(home=self.team.id, matchup="Valley vs North")
        self.assertIsNone(self.match("Valley vs Central and Valley vs North"))

    def test_api_explicit_home_and_away_games_are_allowed(self):
        for side in ("home", "away"):
            with self.subTest(side=side):
                game = self.game(**{side: self.team.id})
                response = self.start(game_id=game.id, title="Unrelated title")
                self.assertEqual(response.status_code, 201, response.text)
                self.assertEqual(response.json()["upload"]["game_id"], game.id)

    def test_api_denies_foreign_legacy_and_missing_ids_without_side_effects(self):
        foreign = self.game(home=self.other.id)
        legacy = self.game()
        for game_id in (foreign.id, legacy.id, 99999):
            with self.subTest(game_id=game_id):
                response = self.start(game_id=game_id)
                self.assertEqual(response.status_code, 404, response.text)
                self.assertEqual(response.json(), {"detail": "Game not found"})
                self.assertEqual(self.db.query(GameUpload).count(), 0)
                self.create_storage.assert_not_called()
                self.storage_url.assert_not_called()
                self.launch.assert_not_called()
                self.process.assert_not_called()

    def test_api_automatic_matching_ignores_newer_foreign_game(self):
        owned = self.game(away=self.team.id)
        self.game(home=self.other.id, days=10)
        response = self.start()
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["upload"]["game_id"], owned.id)

    def test_api_repeated_matchup_abstains_but_explicit_selection_works(self):
        selected = self.game(home=self.team.id)
        self.game(away=self.team.id, days=10)
        automatic = self.start()
        self.assertEqual(automatic.status_code, 201, automatic.text)
        self.assertIsNone(automatic.json()["upload"]["game_id"])
        explicit = self.start(game_id=selected.id)
        self.assertEqual(explicit.status_code, 201, explicit.text)
        self.assertEqual(explicit.json()["upload"]["game_id"], selected.id)

    def test_api_automatic_matching_leaves_ineligible_or_unrelated_film_unlinked(self):
        self.game(home=self.other.id)
        self.game()
        response = self.start()
        self.assertEqual(response.status_code, 201, response.text)
        self.assertIsNone(response.json()["upload"]["game_id"])
        self.game(home=self.team.id)
        unrelated = self.start(title="Practice")
        self.assertEqual(unrelated.status_code, 201, unrelated.text)
        self.assertIsNone(unrelated.json()["upload"]["game_id"])

    def test_late_game_only_links_home_and_away_owned_uploads(self):
        owned = self.upload()
        away_owned = self.upload(team_id=self.other.id)
        third_team = Team(name="Third")
        self.db.add(third_team)
        self.db.commit()
        foreign = self.upload(team_id=third_team.id)
        unrelated = self.upload(title="Practice")
        game = self.game(home=self.team.id, away=self.other.id)
        self.assertEqual(link_uploads_to_game(self.db, game), 2)
        self.db.expire_all()
        self.assertEqual(owned.game_id, game.id)
        self.assertEqual(away_owned.game_id, game.id)
        self.assertIsNone(foreign.game_id)
        self.assertIsNone(unrelated.game_id)
        self.assertEqual(link_uploads_to_game(self.db, game), 0)

    def test_late_legacy_game_does_not_link_uploads(self):
        upload = self.upload()
        self.assertEqual(link_uploads_to_game(self.db, self.game()), 0)
        self.assertIsNone(upload.game_id)

    def test_late_ambiguity_is_evaluated_per_upload_team(self):
        self.game(home=self.team.id)
        home_upload = self.upload()
        away_upload = self.upload(team_id=self.other.id)
        game = self.game(home=self.team.id, away=self.other.id, days=10)
        self.assertEqual(link_uploads_to_game(self.db, game), 1)
        self.db.expire_all()
        self.assertIsNone(home_upload.game_id)
        self.assertEqual(away_upload.game_id, game.id)

    def test_late_game_abstains_on_ambiguity_and_preserves_existing_links(self):
        existing = self.game(home=self.team.id)
        linked = self.upload(game_id=existing.id)
        unlinked = self.upload()
        repeated = self.game(home=self.team.id, days=10)
        self.assertEqual(link_uploads_to_game(self.db, repeated), 0)
        self.assertEqual(linked.game_id, existing.id)
        self.assertIsNone(unlinked.game_id)

    def test_late_pending_game_is_visible_with_autoflush_disabled(self):
        upload = self.upload()
        game = Game(matchup=upload.title, scheduled_at=datetime(2026, 1, 1), home_team_id=self.team.id)
        self.db.add(game)
        self.assertEqual(link_uploads_to_game(self.db, game), 1)
        self.db.expire_all()
        self.assertIsNotNone(game.id)
        self.assertEqual(upload.game_id, game.id)

    def test_late_pending_duplicate_does_not_choose_existing_game(self):
        existing = self.game(home=self.team.id)
        upload = self.upload()
        self.db.add(Game(matchup=existing.matchup, scheduled_at=existing.scheduled_at, home_team_id=self.team.id))
        self.assertEqual(link_uploads_to_game(self.db, existing), 0)
        self.assertIsNone(upload.game_id)

    def test_game_creation_api_only_links_owned_uploads(self):
        owned = self.upload()
        foreign = self.upload(team_id=self.other.id)
        response = self.client.post(f"{self.base_url}/games", json={
            "matchup": "Valley vs Central", "scheduled_at": "2026-01-01T00:00:00",
        })
        self.assertEqual(response.status_code, 201, response.text)
        self.db.expire_all()
        self.assertEqual(owned.game_id, response.json()["id"])
        self.assertIsNone(foreign.game_id)

    def test_link_import_uses_same_team_scoped_policy_without_exposing_source(self):
        owned = self.game(away=self.team.id)
        self.game(home=self.other.id, days=10)
        source = "https://cdn.example/film.mp4?token=private"
        response = self.client.post(f"{self.base_url}/film/import", json={
            "title": "Full game", "notes": "Valley vs Central", "source_url": source,
        })
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()["game_id"], owned.id)
        self.assertNotIn(source, response.text)
        self.assertNotIn("private", response.text)
        self.launch.assert_called_once()

    def test_link_import_abstains_for_repeated_foreign_legacy_and_unrelated_games(self):
        self.game(home=self.team.id)
        self.game(away=self.team.id, days=10)
        self.game(home=self.other.id, matchup="Foreign matchup")
        self.game(matchup="Legacy matchup")
        for title in ("Valley vs Central", "Foreign matchup", "Legacy matchup", "Practice"):
            with self.subTest(title=title):
                response = self.client.post(f"{self.base_url}/film/import", json={
                    "title": title, "source_url": "https://cdn.example/film.mp4?token=private",
                })
                self.assertEqual(response.status_code, 202, response.text)
                self.assertIsNone(response.json()["game_id"])
                self.assertNotIn("private", response.text)
