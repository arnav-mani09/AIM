import os
import unittest
from datetime import datetime, timedelta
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
from app.api.v1.routes import film
from app.models import Base, Game, GameUpload, Team, TeamMembership, User
from app.models.film_segment import FilmSegment
from app.models.shot_event import ShotEvent


class FilmGameRecoveryTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.addCleanup(self.db.close)
        self.user = User(email="coach@example.invalid", hashed_password="unused")
        self.team = Team(name="Valley")
        self.other = Team(name="Other")
        self.db.add_all([self.user, self.team, self.other])
        self.db.flush()
        self.membership = TeamMembership(team_id=self.team.id, user_id=self.user.id, role="coach")
        self.upload = GameUpload(team_id=self.team.id, uploaded_by_id=self.user.id,
                                 title="Unrelated title", storage_url="local.mp4", status="processing",
                                 processing_started_at=datetime(2026, 1, 1), processing_job_id="existing-job")
        self.games = [Game(matchup="Valley vs Central", scheduled_at=datetime(2026, 1, 1) + timedelta(days=day),
                           home_team_id=self.team.id if day == 0 else self.other.id,
                           away_team_id=self.other.id if day == 0 else self.team.id) for day in (0, 10)]
        self.db.add_all([self.membership, self.upload, *self.games])
        self.db.commit()
        self.db.add(FilmSegment(upload_id=self.upload.id, start_second=1, end_second=10))
        for kind in ("shot", "ast", "stl"):
            self.db.add(ShotEvent(upload_id=self.upload.id, type=kind, t=2, team="valley",
                                  shot_type="fg2", made=False, confidence=0.5))
        self.db.commit()
        app = FastAPI()
        app.include_router(film.router, prefix="/api/v1")
        app.dependency_overrides[deps.get_db_session] = lambda: self.db
        app.dependency_overrides[deps.get_current_user] = lambda: self.user
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.url = f"/api/v1/teams/{self.team.id}/film/{self.upload.id}/game"
        self.before = self.snapshot()
        for target in ("_refresh_processing", "_process_upload_async", "launch_import"):
            patcher = patch.object(film, target, side_effect=AssertionError("Processing forbidden"))
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def snapshot(self):
        self.db.expire_all()
        return {
            model.__tablename__: [
                {column.name: getattr(row, column.name) for column in model.__table__.columns
                 if model is not GameUpload or column.name != "game_id"}
                for row in self.db.query(model).order_by(model.id).all()
            ] for model in (GameUpload, ShotEvent, FilmSegment, Game)
        }

    def update(self, game_id):
        return self.client.patch(self.url, json={"game_id": game_id})

    def test_link_relink_repeat_and_unlink_preserve_every_other_column(self):
        for game in (*self.games, self.games[1], None, None):
            response = self.update(game.id if game else None)
            self.assertEqual(response.status_code, 200, response.text)
            body = response.json()
            self.assertEqual(body["game_id"], game.id if game else None)
            self.assertEqual(body["game_matchup"], game.matchup if game else None)
            self.assertEqual(body["game_scheduled_at"], game.scheduled_at.isoformat() if game else None)
            self.assertEqual(self.upload.game_id, game.id if game else None)
            self.assertEqual(self.snapshot(), self.before)

    def test_admin_can_manage(self):
        self.membership.role = "admin"
        self.db.commit()
        self.assertEqual(self.update(self.games[0].id).status_code, 200)

    def test_uploader_and_team_creator_without_role_cannot_manage(self):
        self.team.created_by_id = self.user.id
        self.membership.role = "member"
        self.db.commit()
        for game_id in (self.games[0].id, None, 99999):
            self.assertEqual(self.update(game_id).status_code, 403)
        self.assertEqual(self.snapshot(), self.before)

    def test_outsider_cannot_manage(self):
        self.db.delete(self.membership)
        self.db.commit()
        self.assertEqual(self.update(self.games[0].id).status_code, 403)
        self.assertEqual(self.snapshot(), self.before)

    def test_foreign_team_membership_does_not_authorize_path_team(self):
        self.membership.team_id = self.other.id
        self.db.commit()
        self.assertEqual(self.update(self.games[0].id).status_code, 403)

    def test_foreign_and_missing_uploads_share_404(self):
        foreign = GameUpload(team_id=self.other.id, title="Private", storage_url="private.mp4")
        self.db.add(foreign)
        self.db.commit()
        before = self.snapshot()
        for upload_id in (foreign.id, 99999):
            url = f"/api/v1/teams/{self.team.id}/film/{upload_id}/game"
            response = self.client.patch(url, json={"game_id": self.games[0].id})
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json(), {"detail": "Upload not found"})
        self.assertEqual(self.snapshot(), before)

    def test_foreign_teamless_and_missing_games_preserve_existing_link(self):
        self.assertEqual(self.update(self.games[0].id).status_code, 200)
        foreign = Game(matchup="Private", home_team_id=self.other.id, scheduled_at=datetime(2026, 1, 1))
        teamless = Game(matchup="Legacy", scheduled_at=datetime(2026, 1, 1))
        self.db.add_all([foreign, teamless])
        self.db.commit()
        before = self.snapshot()
        for game_id in (foreign.id, teamless.id, 99999):
            response = self.update(game_id)
            self.assertEqual(response.status_code, 404)
            self.assertEqual(response.json(), {"detail": "Game not found"})
            self.assertEqual(self.upload.game_id, self.games[0].id)
        self.assertEqual(self.snapshot(), before)

    def test_body_requires_explicit_strict_game_id(self):
        for payload in ({}, {"game_id": True}, {"game_id": "1"}, {"game_id": 1.5},
                        {"game_id": None, "title": "Unexpected"}):
            response = self.client.patch(self.url, json=payload)
            self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.snapshot(), self.before)


if __name__ == "__main__":
    unittest.main()
