"""Offline regressions: python -m unittest tests.test_clip_boundaries -v."""

import os
import unittest
from datetime import datetime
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
from app.api.v1.routes import clips, film, games
from app.models import Base, Clip, ClipPossessionLink, FilmSegment, Game, GameUpload, Player, Possession, Team
from app.services.clip_stats import hydrate_clip_stats, link_clip_to_possessions
from app.services.film_ranges import MAX_FILM_SECOND, valid_film_range


class ClipBoundariesTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine, autoflush=False)()
        self.addCleanup(self.db.close)
        self.team = self.save(Team(name="Home"))
        self.opponent = self.save(Team(name="Opponent"))
        self.foreign = self.save(Team(name="Foreign"))
        self.game = self.make_game(home=self.team.id, away=self.opponent.id)
        self.other_game = self.make_game(home=self.team.id)
        self.foreign_game = self.make_game(home=self.foreign.id)
        self.teamless_game = self.make_game()
        app = FastAPI()
        app.include_router(clips.router, prefix="/api/v1")
        app.include_router(film.router, prefix="/api/v1")
        app.include_router(games.router, prefix="/api/v1")
        app.dependency_overrides[deps.get_db_session] = lambda: self.db
        app.dependency_overrides[deps.require_team_membership] = lambda: True
        app.dependency_overrides[deps.get_current_user] = lambda: SimpleNamespace(id=None)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.url = f"/api/v1/teams/{self.team.id}/clips"
        self.put = self.mock(patch.object(clips.storage, "put_object"))
        self.mock(patch.object(clips.storage, "to_storage_url", side_effect=lambda key: f"r2://test/{key}"))
        self.presign = self.mock(patch.object(clips.storage, "presign_download", return_value="https://example.invalid/video"))
        self.mock(patch("socket.socket.connect", side_effect=AssertionError("Live network forbidden")))

    def mock(self, patcher):
        mocked = patcher.start()
        self.addCleanup(patcher.stop)
        return mocked

    def save(self, entity):
        self.db.add(entity)
        self.db.commit()
        return entity

    def make_game(self, *, home=None, away=None):
        return self.save(Game(matchup="Same matchup", scheduled_at=datetime(2026, 1, 1),
                              home_team_id=home, away_team_id=away))

    def make_clip(self, **overrides):
        values = dict(team_id=self.team.id, game_id=self.game.id, title="Clip",
                      storage_url="r2://test/stale-clip.mp4", source_start_second=10, source_end_second=20)
        values.update(overrides)
        return self.save(Clip(**values))

    def make_source(self, **overrides):
        values = dict(team_id=self.team.id, game_id=self.game.id, title="Film",
                      storage_url="r2://test/source.mp4", proxy_url="r2://test/proxy.mp4")
        values.update(overrides)
        return self.save(GameUpload(**values))

    def possession(self, **overrides):
        values = dict(game_id=self.game.id, label="Touch", video_start_second=12, video_end_second=15)
        values.update(overrides)
        return self.save(Possession(**values))

    def linked_ids(self, clip):
        return {row.possession_id for row in self.db.query(ClipPossessionLink).filter_by(clip_id=clip.id)}

    def test_upload_rejects_foreign_teamless_and_missing_games_before_storage(self):
        for game_id in (self.foreign_game.id, self.teamless_game.id, 999999):
            with self.subTest(game_id=game_id):
                response = self.client.post(self.url, data={"title": "Clip", "game_id": game_id},
                                            files={"file": ("clip.mp4", b"video", "video/mp4")})
                self.assertEqual(response.status_code, 404, response.text)
                self.put.assert_not_called()
                self.assertEqual(self.db.query(Clip).count(), 0)

    def test_upload_accepts_home_away_and_omitted_games(self):
        away_game = self.make_game(away=self.team.id)
        for game_id in (self.game.id, away_game.id, None):
            with self.subTest(game_id=game_id):
                data = {"title": "Clip"}
                if game_id is not None:
                    data["game_id"] = game_id
                response = self.client.post(self.url, data=data, files={"file": ("clip.mp4", b"video", "video/mp4")})
                self.assertEqual(response.status_code, 201, response.text)
                self.assertEqual(response.json()["game_id"], game_id)
                self.assertIsNone(response.json()["stats_summary"])
        self.assertEqual(self.put.call_count, 3)

    def test_matching_only_authorized_game_keeps_opponent_and_unassigned_players(self):
        own_player = self.save(Player(team_id=self.team.id, name="Home Player", jersey_number="1"))
        opponent = self.save(Player(team_id=self.opponent.id, name="Opponent Player", jersey_number="2"))
        expected = {self.possession(player_id=player_id).id for player_id in (own_player.id, opponent.id, None)}
        self.possession(game_id=self.other_game.id)
        self.possession(game_id=self.foreign_game.id)
        self.possession(game_id=self.teamless_game.id)
        for start, end in ((0, 10), (20, 25), (None, 15), (12, None), (15, 12), (-1, 15)):
            self.possession(video_start_second=start, video_end_second=end)
        source = self.make_source()
        clip = self.make_clip(source_upload_id=source.id)
        link_clip_to_possessions(self.db, clip)
        self.assertEqual(self.linked_ids(clip), expected)
        hydrate_clip_stats(self.db, clip)
        self.assertEqual(clip.stats_summary["total_possessions"], 3)
        self.assertEqual({row["player"] for row in clip.possession_context}, {"Home Player", "Opponent Player", None})

    def test_invalid_game_boundaries_never_link_or_hydrate(self):
        for overrides in ({"game_id": None}, {"game_id": self.foreign_game.id},
                          {"game_id": self.teamless_game.id}, {"game_id": 999999}, {"team_id": None}):
            with self.subTest(overrides=overrides):
                clip = self.make_clip(**overrides)
                possession = self.possession(game_id=clip.game_id or self.game.id)
                self.save(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
                clip.stats_summary = {"stale": True}
                clip.possession_context = [{"stale": True}]
                hydrate_clip_stats(self.db, clip)
                self.assertIsNone(clip.stats_summary)
                self.assertEqual(clip.possession_context, [])
                link_clip_to_possessions(self.db, clip)
                self.assertEqual(self.linked_ids(clip), set())

    def test_historical_foreign_links_filtered_on_detail_and_list_without_rewriting(self):
        opponent = self.save(Player(team_id=self.opponent.id, name="Opponent Player", jersey_number="2"))
        valid = self.possession(player_id=opponent.id)
        invalid = self.possession(game_id=self.other_game.id)
        clip = self.make_clip()
        for possession in (valid, invalid):
            self.save(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
        for url in (self.url, f"{self.url}/{clip.id}"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()[0] if url == self.url else response.json()
            self.assertEqual([row["possession_id"] for row in data["possession_context"]], [valid.id])
            self.assertEqual(data["stats_summary"]["total_possessions"], 1)
            self.assertEqual(data["possession_context"][0]["player"], "Opponent Player")
        self.assertEqual(self.linked_ids(clip), {valid.id, invalid.id})

    def test_relink_replaces_stale_links_even_without_new_matches_or_valid_range(self):
        possession = self.possession()
        for overrides in ({}, {"source_start_second": None}, {"source_end_second": None},
                          {"source_start_second": 20}, {"source_start_second": -1}):
            with self.subTest(overrides=overrides):
                clip = self.make_clip(source_upload_id=self.make_source().id, **overrides)
                self.save(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
                possession.video_start_second = 30
                possession.video_end_second = 40
                self.db.commit()
                link_clip_to_possessions(self.db, clip)
                self.assertEqual(self.linked_ids(clip), set())

    def test_historical_player_labels_require_participating_team_on_detail_and_list(self):
        players = [
            self.save(Player(team_id=self.team.id, name="Home Player", jersey_number="1")),
            self.save(Player(team_id=self.opponent.id, name="Away Player", jersey_number="2")),
            self.save(Player(team_id=self.foreign.id, name="Unrelated Player", jersey_number="3")),
            self.save(Player(team_id=None, name="Unassigned Player", jersey_number="4")),
        ]
        possessions = [self.possession(player_id=player.id) for player in players]
        possessions.append(self.possession())
        for source_backed in (False, True):
            with self.subTest(source_backed=source_backed):
                clip = self.make_clip(**({"source_upload_id": self.make_source().id} if source_backed else {}))
                for possession in possessions:
                    self.save(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
                for url in (self.url, f"{self.url}/{clip.id}"):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 200, response.text)
                    data = next(row for row in response.json() if row["id"] == clip.id) if url == self.url else response.json()
                    contexts = {row["possession_id"]: row for row in data["possession_context"]}
                    self.assertEqual(set(contexts), {possession.id for possession in possessions})
                    for possession, name, team in zip(possessions, ("Home Player", "Away Player", None, None, None),
                                                      ("Home", "Opponent", None, None, None)):
                        self.assertEqual(contexts[possession.id]["player"], name)
                        self.assertEqual(contexts[possession.id]["team"], team)
                    self.assertEqual(data["stats_summary"]["total_possessions"], 5)
                    self.assertEqual({row["player"] for row in data["stats_summary"]["players"]},
                                     {"Home Player", "Away Player"})
                self.assertEqual(self.linked_ids(clip), {possession.id for possession in possessions})
        for possession, player in zip(possessions, players):
            self.assertEqual(self.db.get(Possession, possession.id).player_id, player.id)

    def test_home_only_game_does_not_label_teamless_players(self):
        player = self.save(Player(team_id=None, name="No Team", jersey_number="4"))
        possession = self.possession(game_id=self.other_game.id, player_id=player.id)
        clip = self.make_clip(game_id=self.other_game.id)
        self.save(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
        hydrate_clip_stats(self.db, clip)
        self.assertIsNone(clip.possession_context[0]["player"])
        self.assertIsNone(clip.possession_context[0]["team"])
        self.assertEqual(clip.stats_summary, {"total_possessions": 1, "players": []})

    def test_rehydration_removes_labels_after_player_moves_outside_game(self):
        player = self.save(Player(team_id=self.team.id, name="Moved Player", jersey_number="5"))
        possession = self.possession(player_id=player.id)
        clip = self.make_clip()
        self.save(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
        hydrate_clip_stats(self.db, clip)
        self.assertEqual(clip.possession_context[0]["player"], "Moved Player")
        player.team_id = self.foreign.id
        self.db.commit()
        hydrate_clip_stats(self.db, clip)
        self.assertIsNone(clip.possession_context[0]["player"])
        self.assertIsNone(clip.possession_context[0]["team"])
        self.assertEqual(clip.stats_summary["players"], [])

    def test_same_name_players_keep_separate_summary_counts_and_identity(self):
        players = [
            self.save(Player(team_id=self.team.id, name="Alex Smith", jersey_number="12")),
            self.save(Player(team_id=self.team.id, name="Alex Smith", jersey_number="23")),
            self.save(Player(team_id=self.opponent.id, name="Alex Smith", jersey_number="12")),
        ]
        clip = self.make_clip()
        for player, count in zip(players, (3, 2, 1)):
            for _ in range(count):
                possession = self.possession(player_id=player.id)
                self.save(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
        for url in (self.url, f"{self.url}/{clip.id}"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, response.text)
            data = response.json()[0] if url == self.url else response.json()
            self.assertEqual(data["stats_summary"]["total_possessions"], 6)
            summary = data["stats_summary"]["players"]
            self.assertEqual(len(summary), 3)
            by_player = {row["player_id"]: row for row in summary}
            for player, count in zip(players, (3, 2, 1)):
                self.assertEqual(by_player[player.id], {
                    "player_id": player.id, "team_id": player.team_id,
                    "player": "Alex Smith", "jersey_number": player.jersey_number,
                    "team": "Home" if player.team_id == self.team.id else "Opponent",
                    "touches": count,
                })

    def test_source_mismatches_block_linking_hydration_and_playback_without_fallback(self):
        sources = [self.make_source(team_id=self.foreign.id), self.make_source(game_id=self.other_game.id),
                   self.make_source(game_id=None)]
        for source_id in [source.id for source in sources] + [999999]:
            with self.subTest(source_id=source_id):
                clip = self.make_clip(source_upload_id=source_id)
                possession = self.possession()
                self.save(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
                hydrate_clip_stats(self.db, clip)
                self.assertEqual(clip.possession_context, [])
                self.assertIsNone(clip.stats_summary)
                link_clip_to_possessions(self.db, clip)
                self.assertEqual(self.linked_ids(clip), set())
                response = self.client.get(f"{self.url}/{clip.id}/playback")
                self.assertEqual(response.status_code, 404, response.text)
                self.presign.assert_not_called()

    def test_playback_rejects_unauthorized_source_game(self):
        for game_id in (self.foreign_game.id, self.teamless_game.id):
            with self.subTest(game_id=game_id):
                source = self.make_source(game_id=self.game.id if game_id is None else game_id)
                clip = self.make_clip(game_id=game_id, source_upload_id=source.id)
                response = self.client.get(f"{self.url}/{clip.id}/playback")
                self.assertEqual(response.status_code, 404, response.text)
                self.presign.assert_not_called()

    def test_late_source_game_link_preserves_playback_and_enables_scoped_stats(self):
        source = self.make_source(game_id=None)
        clip = self.make_clip(game_id=None, source_upload_id=source.id)
        response = self.client.get(f"{self.url}/{clip.id}/playback")
        self.assertEqual(response.status_code, 200, response.text)
        source.game_id = self.game.id
        self.db.commit()
        valid = self.possession()
        self.possession(game_id=self.other_game.id)
        response = self.client.get(f"{self.url}/{clip.id}/playback")
        self.assertEqual(response.status_code, 200, response.text)
        link_clip_to_possessions(self.db, clip)
        hydrate_clip_stats(self.db, clip)
        self.assertEqual(self.linked_ids(clip), {valid.id})
        self.assertEqual(clip.stats_summary["total_possessions"], 1)
        self.assertIsNone(clip.game_id)

    def test_null_clip_game_cannot_adopt_foreign_source_game(self):
        source = self.make_source(game_id=self.foreign_game.id)
        clip = self.make_clip(game_id=None, source_upload_id=source.id)
        response = self.client.get(f"{self.url}/{clip.id}/playback")
        self.assertEqual(response.status_code, 404, response.text)
        self.presign.assert_not_called()
        link_clip_to_possessions(self.db, clip)
        self.assertEqual(self.linked_ids(clip), set())

    def test_playback_uses_validated_source_not_stale_clip_url(self):
        for proxy_url, expected in (("r2://test/proxy.mp4", "proxy.mp4"), (None, "source.mp4")):
            with self.subTest(proxy_url=proxy_url):
                source = self.make_source(proxy_url=proxy_url)
                clip = self.make_clip(source_upload_id=source.id)
                response = self.client.get(f"{self.url}/{clip.id}/playback")
                self.assertEqual(response.status_code, 200, response.text)
                self.presign.assert_called_with(expected)

    def test_unassociated_source_can_play_but_has_no_stats(self):
        source = self.make_source(game_id=None)
        clip = self.make_clip(game_id=None, source_upload_id=source.id)
        response = self.client.get(f"{self.url}/{clip.id}/playback")
        self.assertEqual(response.status_code, 200, response.text)
        self.presign.assert_called_once_with("proxy.mp4")
        link_clip_to_possessions(self.db, clip)
        hydrate_clip_stats(self.db, clip)
        self.assertIsNone(clip.stats_summary)

    def test_standalone_playback_and_team_lookup_remain_scoped(self):
        clip = self.make_clip(game_id=None)
        response = self.client.get(f"{self.url}/{clip.id}/playback")
        self.assertEqual(response.status_code, 200, response.text)
        self.presign.assert_called_once_with("stale-clip.mp4")
        foreign_clip = self.make_clip(team_id=self.foreign.id)
        self.presign.reset_mock()
        for suffix in ("", "/playback"):
            response = self.client.get(f"{self.url}/{foreign_clip.id}{suffix}")
            self.assertEqual(response.status_code, 404, response.text)
        self.presign.assert_not_called()

    def test_segment_publish_caller_links_only_upload_game(self):
        source = self.make_source()
        segment = self.save(FilmSegment(upload_id=source.id, start_second=10, end_second=20, label="Play"))
        expected = self.possession()
        self.possession(game_id=self.other_game.id)
        response = self.client.post(
            f"/api/v1/teams/{self.team.id}/film/{source.id}/segments/{segment.id}/publish"
        )
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()
        self.assertEqual(data["game_id"], self.game.id)
        self.assertEqual(data["source_upload_id"], source.id)
        self.assertEqual([row["possession_id"] for row in data["possession_context"]], [expected.id])

    def test_published_clip_includes_possessions_logged_later_without_read_writes(self):
        source = self.make_source(duration_seconds=60)
        segment = self.save(FilmSegment(upload_id=source.id, start_second=10, end_second=20))
        published = self.client.post(
            f"/api/v1/teams/{self.team.id}/film/{source.id}/segments/{segment.id}/publish")
        self.assertEqual(published.status_code, 201, published.text)
        clip_id = published.json()["id"]
        created = self.client.post(f"/api/v1/teams/{self.team.id}/games/{self.game.id}/possessions",
                                   json={"label": "Late rebound", "video_start_second": 12, "video_end_second": 15})
        self.assertEqual(created.status_code, 201, created.text)
        possession_id = created.json()["id"]
        self.possession(game_id=self.other_game.id, label="Other game")
        with patch.object(self.db, "commit", side_effect=AssertionError("GET must not commit")):
            for url in (self.url, f"{self.url}/{clip_id}"):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, response.text)
                data = response.json()[0] if url == self.url else response.json()
                self.assertEqual([row["possession_id"] for row in data["possession_context"]], [possession_id])
                self.assertEqual(data["stats_summary"]["total_possessions"], 1)
        self.assertEqual(self.db.query(ClipPossessionLink).filter_by(clip_id=clip_id).count(), 0)

    def test_clip_context_follows_possession_timing_edits_and_deletion(self):
        source = self.make_source()
        clip = self.make_clip(source_upload_id=source.id)
        possession = self.possession(team_id=self.team.id, video_start_second=30, video_end_second=35)
        link_clip_to_possessions(self.db, clip)
        event_url = f"/api/v1/teams/{self.team.id}/games/{self.game.id}/possessions/{possession.id}"
        for start, end, expected in ((12, 15, [possession.id]), (20, 25, []), (19, 21, [possession.id])):
            with self.subTest(start=start, end=end):
                changed = self.client.patch(event_url, json={"video_start_second": start, "video_end_second": end})
                self.assertEqual(changed.status_code, 200, changed.text)
                response = self.client.get(f"{self.url}/{clip.id}")
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual([row["possession_id"] for row in response.json()["possession_context"]], expected)
        deleted = self.client.delete(event_url)
        self.assertEqual(deleted.status_code, 204, deleted.text)
        response = self.client.get(f"{self.url}/{clip.id}")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["possession_context"], [])
        self.assertIsNone(response.json()["stats_summary"])

    def test_clip_context_uses_late_authorized_source_association(self):
        source = self.make_source(game_id=None)
        clip = self.make_clip(game_id=None, source_upload_id=source.id)
        expected = self.possession()
        self.possession(game_id=self.other_game.id)
        link_clip_to_possessions(self.db, clip)
        self.assertEqual(self.linked_ids(clip), set())
        source.game_id = self.game.id
        self.db.commit()
        response = self.client.get(f"{self.url}/{clip.id}")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual([row["possession_id"] for row in response.json()["possession_context"]], [expected.id])
        self.assertEqual(response.json()["stats_summary"]["total_possessions"], 1)

    def test_explicit_coach_rejection_removes_clip_context_until_restored(self):
        self.client.app.dependency_overrides[deps.require_team_membership] = lambda: SimpleNamespace(role="coach")
        clip = self.make_clip(source_upload_id=self.make_source().id)
        event = self.possession(team_id=self.team.id)
        pending = self.possession(team_id=self.team.id, review_status="pending")
        link_clip_to_possessions(self.db, clip)
        event_url = f"/api/v1/teams/{self.team.id}/games/{self.game.id}/possessions/{event.id}"
        for review_status, expected in (("rejected", [pending.id]), ("confirmed", [event.id, pending.id])):
            with self.subTest(review_status=review_status):
                changed = self.client.patch(event_url, json={"review_status": review_status})
                self.assertEqual(changed.status_code, 200, changed.text)
                response = self.client.get(f"{self.url}/{clip.id}")
                self.assertEqual(response.status_code, 200, response.text)
                self.assertCountEqual([row["possession_id"] for row in response.json()["possession_context"]], expected)
                self.assertEqual({row["possession_id"]: row["review_status"] for row in response.json()["possession_context"]},
                                 {possession_id: "pending" if possession_id == pending.id else "confirmed"
                                  for possession_id in expected})
                self.assertEqual(response.json()["stats_summary"]["total_possessions"], len(expected))
        self.assertEqual(self.linked_ids(clip), {event.id, pending.id})

    def test_publication_ignores_previously_rejected_recorded_events(self):
        clip = self.make_clip(source_upload_id=self.make_source().id)
        rejected = self.possession(review_status="rejected")
        pending = self.possession(review_status="pending")
        link_clip_to_possessions(self.db, clip)
        self.assertEqual(self.linked_ids(clip), {pending.id})
        hydrate_clip_stats(self.db, clip)
        self.assertEqual([row["possession_id"] for row in clip.possession_context], [pending.id])
        self.assertEqual(clip.stats_summary["total_possessions"], 1)
        rejected.review_status = "confirmed"
        self.db.commit()
        hydrate_clip_stats(self.db, clip)
        self.assertEqual(clip.stats_summary["total_possessions"], 2)

    def test_segment_creation_rejects_invalid_and_out_of_film_ranges(self):
        source = self.make_source(duration_seconds=30)
        url = f"/api/v1/teams/{self.team.id}/film/{source.id}/segments"
        for start, end in ((-1, 10), (10, 10), (20, 10), (20, 31), (0, 2 ** 31), (True, 10), (0, "10")):
            with self.subTest(start=start, end=end):
                response = self.client.post(url, json={"start_second": start, "end_second": end})
                self.assertIn(response.status_code, (400, 422), response.text)
                self.assertEqual(self.db.query(FilmSegment).count(), 0)

    def test_valid_full_duration_and_unknown_duration_segments_remain_usable(self):
        for duration in (30, None):
            with self.subTest(duration=duration):
                source = self.make_source(duration_seconds=duration)
                url = f"/api/v1/teams/{self.team.id}/film/{source.id}/segments"
                created = self.client.post(url, json={"start_second": 0, "end_second": 30})
                self.assertEqual(created.status_code, 201, created.text)
                published = self.client.post(f"{url}/{created.json()['id']}/publish")
                self.assertEqual(published.status_code, 201, published.text)
                self.assertEqual(published.json()["source_end_second"], 30)

    def test_historical_invalid_segments_cannot_be_published(self):
        source = self.make_source(duration_seconds=30)
        for start, end in ((-1, 10), (10, 10), (20, 10), (20, 31)):
            with self.subTest(start=start, end=end):
                segment = self.save(FilmSegment(upload_id=source.id, start_second=start, end_second=end))
                response = self.client.post(
                    f"/api/v1/teams/{self.team.id}/film/{source.id}/segments/{segment.id}/publish")
                self.assertEqual(response.status_code, 400, response.text)
                self.assertEqual(self.db.query(Clip).count(), 0)

    def test_invalid_source_clip_ranges_do_not_receive_playback_links(self):
        source = self.make_source(duration_seconds=30)
        for start, end in ((None, 10), (0, None), (-1, 10), (10, 10), (20, 10), (20, 31)):
            with self.subTest(start=start, end=end):
                clip = self.make_clip(source_upload_id=source.id, source_start_second=start, source_end_second=end)
                response = self.client.get(f"{self.url}/{clip.id}/playback")
                self.assertEqual(response.status_code, 404, response.text)
                self.presign.assert_not_called()

    def test_source_duration_invalidates_clip_links_and_stale_summary(self):
        source = self.make_source(duration_seconds=30)
        clip = self.make_clip(source_upload_id=source.id, source_end_second=40)
        possession = self.possession()
        self.save(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
        hydrate_clip_stats(self.db, clip)
        self.assertIsNone(clip.stats_summary)
        self.assertEqual(clip.possession_context, [])
        link_clip_to_possessions(self.db, clip)
        self.assertEqual(self.linked_ids(clip), set())

    def test_hydration_rechecks_overlap_and_bounds_of_stored_links(self):
        source = self.make_source(duration_seconds=30)
        clip = self.make_clip(source_upload_id=source.id)
        valid = self.possession()
        outside = self.possession(video_start_second=21, video_end_second=25)
        after_boundary = self.possession(video_start_second=20, video_end_second=25)
        before_boundary = self.possession(video_start_second=5, video_end_second=10)
        reversed_range = self.possession(video_start_second=14, video_end_second=13)
        negative = self.possession(video_start_second=-1, video_end_second=13)
        for possession in (valid, outside, after_boundary, before_boundary, reversed_range, negative):
            self.save(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
        hydrate_clip_stats(self.db, clip)
        self.assertEqual([row["possession_id"] for row in clip.possession_context], [valid.id])
        self.assertEqual(clip.stats_summary["total_possessions"], 1)


class FilmRangeContractTest(unittest.TestCase):
    def test_non_integer_or_missing_bounds_are_invalid(self):
        for start, end in ((None, 10), (0, None), (True, 10), (0, False), (0.0, 10),
                           (0, 10.0), ("0", 10), (0, float("inf")), (float("nan"), 10)):
            with self.subTest(start=start, end=end):
                self.assertFalse(valid_film_range(start, end))

    def test_order_and_storage_limits_are_enforced(self):
        for start, end in ((-1, 10), (10, 10), (20, 10), (0, MAX_FILM_SECOND + 1)):
            with self.subTest(start=start, end=end):
                self.assertFalse(valid_film_range(start, end))
        self.assertTrue(valid_film_range(0, MAX_FILM_SECOND))

    def test_known_duration_is_inclusive_and_unknown_does_not_block(self):
        self.assertTrue(valid_film_range(0, 30, 30))
        self.assertTrue(valid_film_range(29, 30, 30))
        self.assertTrue(valid_film_range(0, 30))
        self.assertFalse(valid_film_range(20, 31, 30))
        self.assertFalse(valid_film_range(0, 1, 0))


if __name__ == "__main__":
    unittest.main()
