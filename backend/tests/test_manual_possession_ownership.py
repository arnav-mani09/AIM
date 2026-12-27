from datetime import datetime
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import games, stats
from app.core.security import create_access_token
from app.models import Base, Clip, Game, Player, Possession, Team, TeamMembership, User
from app.services.clip_stats import hydrate_clip_stats, link_clip_to_possessions


class ManualPossessionOwnershipTest(unittest.TestCase):
    def setUp(self):
        network = patch("socket.socket.connect", side_effect=AssertionError("Network forbidden"))
        network.start()
        self.addCleanup(network.stop)
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.addCleanup(self.db.close)
        coach = User(email="coach@example.com", hashed_password="unused")
        outsider = User(email="outsider@example.com", hashed_password="unused")
        self.home, self.away = Team(name="Home"), Team(name="Away")
        self.db.add_all([coach, outsider, self.home, self.away])
        self.db.flush()
        self.db.add_all([
            TeamMembership(user_id=coach.id, team_id=self.home.id, role="coach"),
            TeamMembership(user_id=coach.id, team_id=self.away.id, role="coach"),
        ])
        self.game = Game(matchup="Home vs Away", scheduled_at=datetime(2026, 12, 24),
                         home_team_id=self.home.id, away_team_id=self.away.id)
        self.home_player = Player(name="Home player", jersey_number="1", team_id=self.home.id)
        self.away_player = Player(name="Away player", jersey_number="2", team_id=self.away.id)
        self.db.add_all([self.game, self.home_player, self.away_player])
        self.db.commit()
        self.headers = {"Authorization": f"Bearer {create_access_token(str(coach.id))}"}
        self.outsider_headers = {"Authorization": f"Bearer {create_access_token(str(outsider.id))}"}
        app = FastAPI()
        app.include_router(games.router, prefix="/api/v1")
        app.include_router(stats.router, prefix="/api/v1")
        app.dependency_overrides[deps.get_db_session] = lambda: self.db
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def url(self, team_id=None):
        return f"/api/v1/teams/{team_id or self.home.id}/games/{self.game.id}/possessions"

    def create(self, *, team_id=None, **payload):
        response = self.client.post(self.url(team_id), headers=self.headers, json={"label": "Team turnover", **payload})
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()

    def listed(self, team_id=None):
        response = self.client.get(self.url(team_id), headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def team_stats(self, team_id):
        response = self.client.get(f"/api/v1/stats/game?team_id={team_id}", headers=self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_playerless_event_is_visible_editable_and_deletable_only_in_its_team(self):
        created = self.create()
        self.assertEqual(self.db.get(Possession, created["id"]).team_id, self.home.id)
        self.assertEqual([event["id"] for event in self.listed()], [created["id"]])
        self.assertEqual(self.listed(self.away.id), [])
        own = f"{self.url()}/{created['id']}"
        other = f"{self.url(self.away.id)}/{created['id']}"
        self.assertEqual(self.client.patch(other, headers=self.headers, json={"label": "Must not change"}).status_code, 404)
        self.assertEqual(self.client.delete(other, headers=self.headers).status_code, 404)
        response = self.client.patch(own, headers=self.headers, json={"label": "Corrected team turnover"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["label"], "Corrected team turnover")
        self.assertEqual(self.client.delete(own, headers=self.headers).status_code, 204)
        self.assertEqual(self.listed(), [])

    def test_shared_creator_does_not_merge_two_teams_playerless_events(self):
        home = self.create()
        away = self.create(team_id=self.away.id)
        self.assertEqual([event["id"] for event in self.listed()], [home["id"]])
        self.assertEqual([event["id"] for event in self.listed(self.away.id)], [away["id"]])
        for team in (self.home, self.away):
            result = self.team_stats(team.id)
            self.assertEqual(result["recorded_event_count"], 1)
            self.assertEqual(result["recorded_shot_attempts"], 0)
            self.assertEqual(result["insights"], [])
            self.assertIsNone(result["summary"]["effective_fg"])

    def test_legacy_unassigned_events_remain_unattributed_but_player_events_remain_visible(self):
        unassigned = Possession(game_id=self.game.id, label="Legacy unassigned", source="manual")
        assigned = Possession(game_id=self.game.id, player_id=self.home_player.id, label="Legacy player", source="manual")
        self.db.add_all([unassigned, assigned])
        self.db.commit()
        created = self.create()
        self.assertEqual({event["id"] for event in self.listed()}, {assigned.id, created["id"]})
        self.assertEqual(self.listed(self.away.id), [])
        for team in (self.home, self.away):
            target = f"{self.url(team.id)}/{unassigned.id}"
            self.assertEqual(self.client.patch(target, headers=self.headers, json={"label": "Guess"}).status_code, 404)
            self.assertEqual(self.client.delete(target, headers=self.headers).status_code, 404)

    def test_client_cannot_override_the_url_team(self):
        response = self.client.post(self.url(), headers=self.headers, json={
            "label": "Owned event", "player_id": self.home_player.id, "team_id": self.away.id,
        })
        self.assertEqual(response.status_code, 201, response.text)
        created = response.json()
        self.assertEqual(self.db.get(Possession, created["id"]).team_id, self.home.id)

    def test_clearing_nonshot_player_preserves_explicit_team_and_visibility(self):
        created = self.create(player_id=self.home_player.id)
        target = f"{self.url()}/{created['id']}"
        for unused in range(2):
            response = self.client.patch(target, headers=self.headers, json={"player_id": None})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertIsNone(response.json()["player_id"])
            self.assertIsNone(response.json()["player_name"])
            self.assertEqual(response.json()["team_id"], self.home.id)
        self.assertEqual([event["id"] for event in self.listed()], [created["id"]])
        self.assertEqual(self.listed(self.away.id), [])
        result = self.team_stats(self.home.id)
        self.assertEqual(result["recorded_event_count"], 1)
        self.assertEqual(result["insights"], [])
        self.assertEqual(self.client.delete(target, headers=self.headers).status_code, 204)

    def test_explicit_legacy_player_correction_retains_authorized_team(self):
        event = Possession(game_id=self.game.id, player_id=self.home_player.id,
                           label="Legacy player event", source="manual")
        self.db.add(event)
        self.db.commit()
        response = self.client.patch(f"{self.url()}/{event.id}", headers=self.headers, json={"player_id": None})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["team_id"], self.home.id)
        self.assertIsNone(response.json()["player_id"])
        self.assertIsNone(response.json()["player_name"])
        self.assertEqual([row["id"] for row in self.listed()], [event.id])
        self.assertEqual(self.listed(self.away.id), [])

    def test_shot_cannot_lose_its_player_or_partially_save_other_changes(self):
        created = self.create(player_id=self.home_player.id, shot_made=True, shot_zone="paint", shot_value=2)
        response = self.client.patch(f"{self.url()}/{created['id']}", headers=self.headers,
                                     json={"player_id": None, "label": "Must not persist"})
        self.assertEqual(response.status_code, 422, response.text)
        self.db.expire_all()
        event = self.db.get(Possession, created["id"])
        self.assertEqual((event.player_id, event.label, event.team_id),
                         (self.home_player.id, "Team turnover", self.home.id))

    def test_playerless_event_cannot_become_a_shot_without_a_shooter(self):
        created = self.create()
        target = f"{self.url()}/{created['id']}"
        response = self.client.patch(target, headers=self.headers, json={
            "label": "Must not persist", "shot_made": True, "shot_zone": "paint", "shot_value": 2,
        })
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(self.db.get(Possession, created["id"]).label, "Team turnover")
        response = self.client.patch(target, headers=self.headers, json={
            "player_id": self.home_player.id, "shot_made": True, "shot_zone": "paint", "shot_value": 2,
        })
        self.assertEqual(response.status_code, 200, response.text)
        chart = self.client.get(f"/api/v1/teams/{self.home.id}/games/{self.game.id}/shot-chart", headers=self.headers)
        self.assertEqual(chart.status_code, 200, chart.text)
        self.assertEqual(chart.json()["total_attempts"], 1)

    def test_playerless_event_cannot_be_assigned_to_an_opponent(self):
        created = self.create()
        response = self.client.patch(f"{self.url()}/{created['id']}", headers=self.headers, json={
            "player_id": self.away_player.id, "label": "Must not persist",
        })
        self.assertEqual(response.status_code, 400, response.text)
        self.db.expire_all()
        event = self.db.get(Possession, created["id"])
        self.assertEqual((event.team_id, event.player_id, event.label), (self.home.id, None, "Team turnover"))

    def test_inconsistent_explicit_owner_and_player_are_not_exposed(self):
        event = Possession(game_id=self.game.id, team_id=self.away.id, player_id=self.home_player.id,
                           label="Inconsistent ownership", source="manual", shot_made=True, shot_zone="paint", shot_value=2)
        self.db.add(event)
        self.db.commit()
        for team in (self.home, self.away):
            self.assertEqual(self.listed(team.id), [])
            self.assertEqual(self.team_stats(team.id)["recorded_event_count"], 0)
            response = self.client.get(f"/api/v1/teams/{team.id}/games/{self.game.id}/shot-chart", headers=self.headers)
            self.assertEqual(response.json()["total_attempts"], 0)
            target = f"{self.url(team.id)}/{event.id}"
            self.assertEqual(self.client.patch(target, headers=self.headers, json={"label": "Denied"}).status_code, 404)
            self.assertEqual(self.client.delete(target, headers=self.headers).status_code, 404)

    def test_rejected_team_events_do_not_inflate_confirmed_stats(self):
        created = self.create()
        response = self.client.patch(f"{self.url()}/{created['id']}", headers=self.headers, json={"review_status": "rejected"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.team_stats(self.home.id)["recorded_event_count"], 0)
        rejected = self.client.get(f"{self.url()}?review_status=rejected", headers=self.headers)
        self.assertEqual([event["id"] for event in rejected.json()], [created["id"]])
        shots = self.client.get(f"{self.url()}?shot_only=true", headers=self.headers)
        self.assertEqual(shots.json(), [])

    def test_clip_context_labels_owned_team_events_without_inventing_players(self):
        home = self.create(video_start_second=12, video_end_second=15)
        away = self.create(team_id=self.away.id, video_start_second=12, video_end_second=15)
        legacy = Possession(game_id=self.game.id, label="Legacy", source="manual",
                            video_start_second=12, video_end_second=15)
        inconsistent = Possession(game_id=self.game.id, team_id=self.away.id, player_id=self.home_player.id,
                                  label="Inconsistent", source="manual", video_start_second=12, video_end_second=15)
        clip = Clip(team_id=self.home.id, game_id=self.game.id, title="Synthetic clip", storage_url="r2://test/clip.mp4",
                    source_start_second=10, source_end_second=20)
        self.db.add_all([legacy, inconsistent, clip])
        self.db.commit()
        link_clip_to_possessions(self.db, clip)
        hydrate_clip_stats(self.db, clip)
        contexts = {context["possession_id"]: context for context in clip.possession_context}
        self.assertEqual(contexts[home["id"]]["team"], "Home")
        self.assertEqual(contexts[away["id"]]["team"], "Away")
        self.assertIsNone(contexts[legacy.id]["team"])
        self.assertIsNone(contexts[inconsistent.id]["team"])
        self.assertTrue(all(context["player"] is None for context in contexts.values()))
        self.assertEqual(clip.stats_summary["players"], [])

    def test_keyed_replays_preserve_team_ownership_and_deleted_tombstones(self):
        identity = str(uuid4())
        home = self.create(client_request_id=identity)
        replay = self.create(client_request_id=identity)
        away = self.create(team_id=self.away.id, client_request_id=identity)
        self.assertEqual(home["id"], replay["id"])
        self.assertNotEqual(home["id"], away["id"])
        self.assertEqual(self.db.get(Possession, away["id"]).team_id, self.away.id)
        self.assertEqual(self.client.delete(f"{self.url()}/{home['id']}", headers=self.headers).status_code, 204)
        result = self.client.post(self.url(), headers=self.headers, json={"label": "Team turnover", "client_request_id": identity})
        self.assertEqual(result.status_code, 409, result.text)

    def test_outsiders_cannot_use_the_owned_playerless_event(self):
        created = self.create()
        target = f"{self.url()}/{created['id']}"
        self.assertEqual(self.client.get(self.url(), headers=self.outsider_headers).status_code, 403)
        self.assertEqual(self.client.post(self.url(), headers=self.outsider_headers, json={"label": "Denied"}).status_code, 403)
        self.assertEqual(self.client.patch(target, headers=self.outsider_headers, json={"label": "Denied"}).status_code, 403)
        self.assertEqual(self.client.delete(target, headers=self.outsider_headers).status_code, 403)


if __name__ == "__main__":
    unittest.main()
