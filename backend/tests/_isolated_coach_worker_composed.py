"""Offline worker-v5 collection through real review, season, scouting and stats routes.

Run in a fresh process: cd backend && .venv/bin/python -m unittest tests.test_coach_worker_composed -v
No main-app lifespan, dotenv, real credentials, or external network is needed.
"""

from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime
import os
import unittest
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings


OFFLINE_ENV = {"DATABASE_URL": "sqlite://", "SECRET_KEY": "composed-test-only-not-a-secret",
               "SENTRY_DSN": "", "DETECTION_ENABLED": "true"}
NETWORK_TARGETS = ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection",
                   "socket.socket.sendto", "socket.getaddrinfo")

with ExitStack() as imports:
    imports.enter_context(patch.dict(os.environ, OFFLINE_ENV, clear=True))
    imports.enter_context(patch.dict(Settings.model_config, {"env_file": None}))
    for target in NETWORK_TARGETS:
        imports.enter_context(patch(target, side_effect=AssertionError("Network forbidden")))
    from app.api import deps
    from app.api.v1.routes import film, games, insights, season, stats
    from app.core.security import create_access_token
    from app.models import Base, Game, GameUpload, ShotEvent, Team, TeamMembership, User


def worker_result():
    return {
        "version": 5, "events_key": "teams/test/game.tracks-v5.events.json",
        "film_key": "teams/test/game.mp4", "teams_guessed": True,
        "window": {"start": 0, "end": 90},
        "events": [
            {"type": "shot", "t": 12.0, "team": "valley", "shot_type": "fg_unknown",
             "point_value_source": "model", "made": True, "confidence": 0.8,
             "detail": {"court_x": 2.0, "court_y": 8.0, "zone": "paint"}},
            {"type": "shot", "t": 24.0, "team": "valley", "shot_type": "fg2",
             "point_value_source": "model", "made": True, "confidence": 0.9},
            {"type": "shot", "t": 36.0, "team": "opponent", "shot_type": "fg3",
             "point_value_source": "model", "made": False, "confidence": 0.7},
        ],
    }


def possession_event(kind, timestamp, team):
    return {"type": kind, "t": timestamp, "team": team, "shot_type": "none",
            "made": False, "confidence": 0.75, "detail": {"film_read": True}}


class CoachWorkerComposedTest(unittest.TestCase):
    def setUp(self):
        patches = ExitStack()
        self.addCleanup(patches.close)
        patches.enter_context(patch.dict(os.environ, OFFLINE_ENV, clear=True))
        patches.enter_context(patch.dict(Settings.model_config, {"env_file": None}))
        patches.enter_context(patch.object(get_settings(), "detection_enabled", True))
        for target in NETWORK_TARGETS:
            patches.enter_context(patch(target, side_effect=AssertionError("Network forbidden")))
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                                    poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as db:
            coach = User(email="coach@example.invalid", hashed_password="unused", is_verified=True)
            outsider = User(email="outsider@example.invalid", hashed_password="unused", is_verified=True)
            team, other = Team(name="Composed"), Team(name="Other")
            db.add_all([coach, outsider, team, other])
            db.flush()
            db.add_all([TeamMembership(team_id=team.id, user_id=coach.id, role="coach"),
                        TeamMembership(team_id=other.id, user_id=outsider.id, role="coach")])
            game = Game(home_team_id=team.id, matchup="Composed vs Visitors",
                        scheduled_at=datetime(2026, 12, 1))
            db.add(game)
            db.flush()
            upload = GameUpload(team_id=team.id, game_id=game.id, title="Worker film",
                                storage_url="r2://aim-film/teams/test/game.mp4", status="ready",
                                duration_seconds=90, detection_status="done",
                                tracks_url="r2://aim-film/teams/test/game.tracks-v5.json.gz")
            db.add(upload)
            db.commit()
            self.team_id, self.other_id = team.id, other.id
            self.upload_id, self.game_id, self.coach_id = upload.id, game.id, coach.id
            self.coach = {"Authorization": f"Bearer {create_access_token(str(coach.id))}"}
            self.outsider = {"Authorization": f"Bearer {create_access_token(str(outsider.id))}"}
        self.base = f"/teams/{self.team_id}"
        self.events = f"{self.base}/film/{self.upload_id}/events"
        self.worker = Mock()
        self.worker.spawn.return_value = Mock(object_id="synthetic-events-call")
        self.dispatch = patches.enter_context(patch(
            "app.services.film_processing.modal.Function.from_name", return_value=self.worker))
        self.call = Mock()
        self.collect = patches.enter_context(patch(
            "app.services.film_processing.modal.FunctionCall.from_id", return_value=self.call))
        app = FastAPI()
        for route in (film, games, season, insights, stats):
            app.include_router(route.router, prefix="/api/v1")

        def get_db():
            with self.Session() as db:
                yield db

        app.dependency_overrides[deps.get_db_session] = get_db
        self.client = patches.enter_context(TestClient(app))

    def request(self, method, path, expected=200, headers=None, **kwargs):
        response = self.client.request(method, f"/api/v1{path}",
                                       headers=self.coach if headers is None else headers, **kwargs)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def ingest(self, result):
        self.call.get.return_value = result
        self.request("POST", f"{self.events}/rerun", expected=202)
        self.dispatch.assert_called_with("aim-film", "make_events")
        self.worker.spawn.assert_called_with(
            "teams/test/game.tracks-v5.json.gz", None, None,
            film_key="teams/test/game.mp4", environment="development")
        review = self.request("GET", self.events)
        self.collect.assert_called_with("synthetic-events-call")
        self.call.get.assert_called_with(timeout=0)
        self.assertEqual(review["status"], "ready")
        self.assertTrue(review["teams_guessed"])
        with self.Session() as db:
            upload = db.get(GameUpload, self.upload_id)
            self.assertEqual(upload.events_status, "done")
            self.assertIsNone(upload.events_job_id)
            self.assertEqual(upload.events_info["version"], 5)
            self.assertEqual(upload.events_url, "r2://aim-film/" + result["events_key"])
            self.assertEqual(db.query(ShotEvent).count(), len(result["events"]))
        return review

    def views(self):
        review = self.request("GET", self.events)
        season_view = self.request("GET", f"{self.base}/season")
        scouting = self.request("GET", f"{self.base}/insights?upload_ids={self.upload_id}")
        self.assertEqual([game["upload_id"] for game in season_view["games"]], [self.upload_id])
        self.assertEqual([game["upload_id"] for game in scouting["games"]], [self.upload_id])
        self.assertEqual(season_view["games"][0]["game_id"], self.game_id)
        self.assertEqual(season_view["pending"], 0)
        return review, season_view, scouting

    def assert_totals(self, expected):
        review, season_view, scouting = self.views()
        for team, values in expected.items():
            for key, value in values.items():
                for surface, line in (("review", review["box_score"][team]),
                                      ("season", season_view["totals"][team]),
                                      ("scouting", scouting["teams"][team])):
                    with self.subTest(surface=surface, team=team, key=key):
                        self.assertEqual(line[key], value)
        return review, season_view, scouting

    def test_unknown_values_and_unavailable_plays_need_no_correction(self):
        self.ingest(worker_result())
        review, season_view, scouting = self.assert_totals({"valley": {
            "fgm": 2, "fga": 2, "fg_unknown_a": 1, "fg_unknown_m": 1,
            "pts": None, "pts_known": 2, "point_coverage": "partial",
            "fg_value_coverage": "partial", "oreb": None, "dreb": None, "reb": None, "to": None}})
        self.assertFalse(review["has_plays"])
        self.assertEqual(review["play_coverage"], {"rebounds": "unavailable", "turnovers": "unavailable"})
        self.assertEqual(season_view["plays_games"], 0)
        for category in ("rebounds", "turnovers"):
            self.assertEqual(season_view["play_coverage"][category],
                             {"complete": 0, "partial": 0, "unavailable": 1})
        report = scouting["teams"]["valley"]
        for key in ("efg_pct", "ts_pct", "pts_per_game", "tov_pct", "oreb_pct", "dreb_pct"):
            self.assertIsNone(report[key], key)
        self.assertEqual(report["play_games"], 0)
        self.assertTrue(all(event["status"] == "draft" for event in review["events"]))
        legacy = self.request("GET", f"/stats/game?team_id={self.team_id}")
        self.assertEqual(legacy["scope"], "recorded_confirmed_events")
        self.assertEqual((legacy["recorded_event_count"], legacy["recorded_shot_attempts"]), (0, 0))
        self.assertEqual(legacy["summary"], {"offensive_rating": None, "effective_fg": None, "turnover_rate": None})
        chart = self.request("GET", f"{self.base}/games/{self.game_id}/shot-chart")
        self.assertEqual(chart["total_attempts"], 0)

    def test_possession_collection_and_optional_correction_propagate(self):
        result = worker_result()
        result["possession"] = {"method": "v2", "film_read": True}
        result["events"] += [possession_event("oreb", 40.0, "valley"),
                             possession_event("dreb", 45.0, "opponent"),
                             possession_event("to", 50.0, "valley"),
                             possession_event("stl", 50.0, "opponent")]
        review = self.ingest(result)
        self.assertEqual(len(review["plays"]), 3)
        self.assertEqual(review["play_coverage"], {"rebounds": "complete", "turnovers": "complete"})
        self.assert_totals({"valley": {"pts": None, "oreb": 1, "reb": 1, "to": 1},
                            "opponent": {"dreb": 1, "reb": 1, "to": 0}})
        unknown = review["events"][0]
        corrected = self.request("PATCH", f"{self.events}/{unknown['id']}", json={"shot_type": "fg3"})
        self.assertEqual((corrected["status"], corrected["point_value_source"]), ("fixed", "manual"))
        rebound = review["plays"][0]
        corrected_play = self.request("PATCH", f"{self.events}/{rebound['id']}", json={"team": "opponent"})
        self.assertEqual((corrected_play["type"], corrected_play["team"]), ("dreb", "opponent"))
        _, season_view, _ = self.assert_totals({"valley": {
            "pts": 5, "pts_known": 5, "fg3m": 1, "fg_unknown_a": 0,
            "point_coverage": "complete", "oreb": 0, "reb": 0, "to": 1},
            "opponent": {"dreb": 2, "reb": 2}})
        self.assertEqual(season_view["games"][0]["reviewed"], 1)
        self.assertEqual(season_view["shots"][0]["point_value_source"], "manual")
        with self.Session() as db:
            event = db.get(ShotEvent, unknown["id"])
            self.assertEqual(event.updated_by_id, self.coach_id)
            self.assertEqual(event.original["shot_type"], "fg_unknown")
        self.ingest(deepcopy(result))
        self.assert_totals({"valley": {"pts": 5, "oreb": 0}, "opponent": {"dreb": 2}})

    def test_failed_possession_is_unavailable_and_cross_team_access_is_denied(self):
        result = worker_result()
        result["possession"] = {"error": "synthetic film read failed"}
        review = self.ingest(result)
        self.assertEqual(review["play_coverage"], {"rebounds": "unavailable", "turnovers": "unavailable"})
        self.assert_totals({"valley": {"reb": None, "to": None, "pts": None}})
        self.collect.reset_mock()
        self.worker.reset_mock()
        paths = [self.events, f"{self.base}/season", f"{self.base}/insights",
                 f"/stats/game?team_id={self.team_id}"]
        for path in paths:
            self.request("GET", path, headers=self.outsider, expected=403)
        self.request("GET", self.events, headers={}, expected=401)
        for method, suffix, payload in (("PATCH", f"/{review['events'][0]['id']}", {"made": False}),
                                        ("POST", "/rerun", None)):
            self.request(method, self.events + suffix, headers=self.outsider, expected=403, json=payload)
            foreign = self.events.replace(self.base, f"/teams/{self.other_id}")
            self.request(method, foreign + suffix, headers=self.outsider, expected=404, json=payload)
        self.request("GET", f"/teams/{self.other_id}/film/{self.upload_id}/events",
                     headers=self.outsider, expected=404)
        self.request("GET", f"/teams/{self.other_id}/insights?upload_ids={self.upload_id}",
                     headers=self.outsider, expected=404)
        self.collect.assert_not_called()
        self.worker.spawn.assert_not_called()
        self.assertEqual(self.request("GET", self.events), review)


if __name__ == "__main__":
    unittest.main()
