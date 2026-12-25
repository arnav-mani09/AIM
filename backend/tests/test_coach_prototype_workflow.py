"""Composed API smoke: real authorization and processing, synthetic transports."""

from contextlib import ExitStack
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import auth, clips, film, games, players, teams
from app.models import Base, Clip, GameUpload, User
from app.services import storage


class CoachPrototypeWorkflowTest(unittest.TestCase):
    def setUp(self):
        patches = ExitStack()
        self.addCleanup(patches.close)
        for target in ("socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection"):
            patches.enter_context(patch(target, side_effect=AssertionError("Network forbidden")))
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool,
        )
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.email = patches.enter_context(patch.object(auth.email_service, "send_verification_email"))
        patches.enter_context(patch.object(film, "SessionLocal", self.Session))
        self.multipart = patches.enter_context(patch.object(
            storage, "create_multipart_upload", return_value="synthetic-multipart",
        ))
        self.parts = [
            {"part_number": 1, "size": film.FILM_PART_BYTES, "etag": "first"},
            {"part_number": 2, "size": 10, "etag": "last"},
        ]
        patches.enter_context(patch.object(storage, "list_parts", return_value=self.parts))
        self.complete = patches.enter_context(patch.object(storage, "complete_multipart_upload"))
        self.sign = patches.enter_context(patch.object(
            storage, "presign_upload_part", return_value="https://storage.invalid/part",
        ))
        self.download = patches.enter_context(patch.object(
            storage, "presign_download", return_value="https://storage.invalid/playback",
        ))
        self.worker = Mock()
        self.worker.spawn.return_value = SimpleNamespace(object_id="synthetic-proxy-job")
        patches.enter_context(patch(
            "app.services.film_processing.modal.Function.from_name", return_value=self.worker,
        ))
        self.worker_call = Mock()
        patches.enter_context(patch(
            "app.services.film_processing.modal.FunctionCall.from_id", return_value=self.worker_call,
        ))
        app = FastAPI()
        for route in (auth, teams, players, games, film, clips):
            app.include_router(route.router, prefix="/api/v1")

        def get_db():
            with self.Session() as db:
                yield db

        app.dependency_overrides[deps.get_db_session] = get_db
        self.client = patches.enter_context(TestClient(app))

    def request(self, method, path, expected=200, headers=None, **kwargs):
        response = self.client.request(method, f"/api/v1{path}", headers=headers, **kwargs)
        self.assertEqual(response.status_code, expected, response.text)
        return response.json()

    def account(self, name):
        email = f"{name}@example.com"
        password = "Synthetic-password-123!"
        registered = self.request("POST", "/auth/register", json={
            "email": email, "password": password, "full_name": name,
        })
        self.assertFalse(registered["is_verified"])
        sent_email, token = self.email.call_args.args
        self.assertEqual(sent_email, email)
        self.request("POST", "/auth/verify", json={"token": token})
        self.request("POST", "/auth/verify", expected=404, json={"token": token})
        with self.Session() as db:
            user = db.get(User, registered["id"])
            self.assertTrue(user.is_verified)
            self.assertIsNone(user.verification_token)
            self.assertNotEqual(user.hashed_password, password)
        login = self.request("POST", "/auth/login", data={"username": email, "password": password})
        return {"Authorization": f"Bearer {login['access_token']}"}

    def test_coach_upload_publish_and_membership_boundaries(self):
        coach, member, outsider = [self.account(name) for name in ("coach", "member", "outsider")]
        self.assertEqual(self.email.call_count, 3)
        team = self.request("POST", "/teams", headers=coach, expected=201, json={"name": "Smoke team"})
        team_id = team["team"]["id"]
        base = f"/teams/{team_id}"
        self.request("GET", f"{base}/players", expected=401)
        self.request("GET", f"{base}/players", expected=403,
                     headers={"Authorization": "Bearer invalid-token"})
        player = {"name": "Synthetic Player", "jersey_number": "12"}
        created = self.request("POST", f"{base}/players", headers=coach, expected=201, json=player)
        invite = self.request("POST", f"{base}/invites", headers=coach, expected=201,
                              json={"role": "member", "max_uses": 1})
        self.request("POST", "/teams/join", headers=member, expected=201, json={"code": invite["code"]})
        self.assertEqual(self.request("GET", f"{base}/players", headers=member)[0]["id"], created["id"])
        self.request("POST", f"{base}/players", headers=member, expected=403, json=player)
        self.request("GET", f"{base}/players", headers=outsider, expected=403)
        game = self.request("POST", f"{base}/games", headers=coach, expected=201, json={
            "matchup": "Smoke vs Visitors", "scheduled_at": "2026-01-01T12:00:00",
        })
        game_path = f"{base}/games/{game['id']}"
        shot = self.request("POST", f"{game_path}/possessions", headers=coach, expected=201, json={
            "player_id": created["id"], "shot_made": True, "shot_zone": "paint", "shot_value": 2,
        })
        shot_path = f"{game_path}/possessions/{shot['id']}"
        chart = self.request("GET", f"{game_path}/shot-chart", headers=member)
        self.assertEqual((chart["total_attempts"], chart["total_makes"]), (1, 1))
        for correction in ({"label": None}, {"shot_zone": None, "shot_made": False}):
            self.request("PATCH", shot_path, headers=coach, expected=422, json=correction)
            self.assertEqual(self.request("GET", f"{game_path}/shot-chart", headers=member), chart)
        corrected = self.request("PATCH", shot_path, headers=coach,
                                 json={"shot_made": False, "label": "Corrected miss"})
        self.assertEqual(corrected["label"], "Corrected miss")
        chart = self.request("GET", f"{game_path}/shot-chart", headers=member)
        self.assertEqual((chart["total_attempts"], chart["total_makes"]), (1, 0))
        payload = {
            "title": "Unrelated title proves explicit association", "game_id": game["id"],
            "filename": "synthetic.mp4", "content_type": "video/mp4",
            "size_bytes": film.FILM_PART_BYTES + 10,
            "client_request_id": "a0e12566-007d-4d11-a2ce-5fe9eb7ef673",
        }
        started = self.request("POST", f"{base}/film/uploads", headers=coach, expected=201, json=payload)
        replay = self.request("POST", f"{base}/film/uploads", headers=coach, expected=201, json=payload)
        upload_id = started["upload"]["id"]
        self.assertEqual(replay["upload"]["id"], upload_id)
        self.assertEqual(started["upload"]["game_id"], game["id"])
        self.assertEqual(started["part_count"], 2)
        self.multipart.assert_called_once()
        self.request("POST", f"{base}/film/uploads", headers=coach, expected=409,
                     json={**payload, "title": "Conflicting replay"})
        upload_path = f"{base}/film/{upload_id}"
        signed = self.request("POST", f"{upload_path}/upload/sign", headers=coach,
                              json={"part_numbers": [1, 2]})
        self.assertEqual([part["part_number"] for part in signed], [1, 2])
        self.assertEqual(self.sign.call_count, 2)
        for attempt in range(2):
            completed = self.request("POST", f"{upload_path}/upload/complete", headers=coach)
            self.assertEqual(completed["status"], "processing")
        self.complete.assert_called_once()
        self.worker.spawn.assert_called_once()
        source_key = self.multipart.call_args.args[0]
        self.complete.assert_called_once_with(source_key, "synthetic-multipart", self.parts)
        self.assertEqual(self.worker.spawn.call_args.args, (source_key,))
        stem = source_key.rsplit(".", 1)[0]
        self.worker_call.get.return_value = {
            "proxy_key": f"{stem}.proxy-720p.mp4", "thumbnail_key": f"{stem}.thumb.jpg",
            "duration_seconds": 60.0,
        }
        ready = self.request("GET", upload_path, headers=member)
        self.assertEqual((ready["status"], ready["duration_seconds"], ready["has_proxy"]), ("ready", 60, True))
        self.worker_call.get.assert_called_once_with(timeout=0)
        self.assertTrue(self.request("GET", f"{upload_path}/segments", headers=member))
        self.request("GET", f"{upload_path}/playback", headers=member)
        self.download.assert_called_with(f"{stem}.proxy-720p.mp4")
        segment = self.request("POST", f"{upload_path}/segments", headers=coach, expected=201,
                               json={"start_second": 5, "end_second": 15, "label": "Coach selection"})
        clip = self.request("POST", f"{upload_path}/segments/{segment['id']}/publish",
                            headers=coach, expected=201)
        self.assertEqual((clip["source_upload_id"], clip["game_id"]), (upload_id, game["id"]))
        self.assertEqual((clip["source_start_second"], clip["source_end_second"]), (5, 15))
        clip_path = f"{base}/clips/{clip['id']}"
        self.assertEqual(self.request("GET", clip_path, headers=member)["id"], clip["id"])
        self.assertEqual(len(self.request("GET", f"{base}/clips", headers=member)), 1)
        self.request("GET", f"{clip_path}/playback", headers=member)
        self.download.assert_called_with(f"{stem}.proxy-720p.mp4")
        other = self.request("POST", "/teams", headers=outsider, expected=201, json={"name": "Other team"})
        other_base = f"/teams/{other['team']['id']}"
        self.download.reset_mock()
        for path in (upload_path, f"{upload_path}/playback", clip_path, f"{clip_path}/playback"):
            self.request("GET", path, headers=outsider, expected=403)
        for suffix in (f"/film/{upload_id}", f"/film/{upload_id}/playback",
                       f"/clips/{clip['id']}", f"/clips/{clip['id']}/playback", f"/games/{game['id']}"):
            self.request("GET", f"{other_base}{suffix}", headers=outsider, expected=404)
        self.download.assert_not_called()
        with self.Session() as db:
            self.assertEqual(db.query(GameUpload).count(), 1)
            self.assertEqual(db.query(Clip).count(), 1)
            upload = db.get(GameUpload, upload_id)
            self.assertIsNone(upload.storage_upload_id)
            self.assertEqual(upload.processing_attempts, 1)


if __name__ == "__main__":
    unittest.main()
