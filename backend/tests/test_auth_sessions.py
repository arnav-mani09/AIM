from contextlib import ExitStack
from datetime import datetime, timedelta
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import auth
from app.core.security import get_password_hash
from app.models import Base, User


class AuthSessionsTest(unittest.TestCase):
    def setUp(self):
        patches = ExitStack()
        self.addCleanup(patches.close)
        for target in ("socket.socket.connect", "socket.create_connection", "socket.getaddrinfo"):
            patches.enter_context(patch(target, side_effect=AssertionError("Network forbidden")))
        self.settings = SimpleNamespace(
            secret_key="offline-session-regression-only", jwt_algorithm="HS256", access_token_expire_minutes=60,
        )
        patches.enter_context(patch.object(deps, "settings", self.settings))
        patches.enter_context(patch.object(auth, "settings", self.settings))
        patches.enter_context(patch("app.core.security.get_settings", return_value=self.settings))
        self.identify = patches.enter_context(patch.object(deps.sentry_sdk, "set_user"))
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.db = sessionmaker(bind=self.engine)()
        self.addCleanup(self.db.close)
        user = User(email="coach@example.com", hashed_password=get_password_hash("synthetic-password"), is_active=True)
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id
        app = FastAPI()
        app.include_router(auth.router, prefix="/api/v1")
        app.dependency_overrides[deps.get_db_session] = lambda: self.db

        @app.get("/protected")
        def protected(user=Depends(deps.get_current_user)):
            return {"id": user.id}

        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.statements = []
        event.listen(self.engine, "before_cursor_execute", self.record_statement)

    def record_statement(self, connection, cursor, statement, parameters, context, executemany):
        self.statements.append(statement)

    def token(self, claims=None, key=None, algorithm=None):
        payload = {"sub": str(self.user_id), "exp": datetime.utcnow() + timedelta(minutes=5)}
        if claims is not None:
            payload.update(claims)
        return jwt.encode(payload, key or self.settings.secret_key, algorithm=algorithm or self.settings.jwt_algorithm)

    def protected(self, token):
        return self.client.get("/protected", headers={"Authorization": f"Bearer {token}"})

    def test_active_login_and_issued_session_still_work(self):
        response = self.client.post("/api/v1/auth/login", data={
            "username": "coach@example.com", "password": "synthetic-password",
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["token_type"], "bearer")
        protected = self.protected(response.json()["access_token"])
        self.assertEqual(protected.status_code, 200, protected.text)
        self.assertEqual(protected.json(), {"id": self.user_id})
        self.identify.assert_called_once_with({"id": str(self.user_id)})

    def test_invalid_subjects_are_rejected_without_querying_users(self):
        for subject in ("not-an-id", "", "0", "-1", "+1", " 1 ", "1.0", "1e0", "01", "١", str(2 ** 31), "9" * 5000):
            with self.subTest(subject=subject[:30]):
                self.statements.clear()
                response = self.protected(self.token({"sub": subject}))
                self.assertIn(response.status_code, (401, 403), response.text)
                self.assertEqual(self.statements, [])
                if subject:
                    self.assertNotIn(subject, response.text)
        self.identify.assert_not_called()

    def test_missing_subject_is_a_controlled_unauthenticated_response(self):
        token = jwt.encode({"exp": datetime.utcnow() + timedelta(minutes=5)}, self.settings.secret_key,
                           algorithm=self.settings.jwt_algorithm)
        self.assertEqual(self.protected(token).status_code, 401)
        self.assertEqual(self.statements, [])

    def test_expired_wrong_key_wrong_algorithm_and_malformed_sessions_are_rejected(self):
        tokens = [
            self.token({"exp": datetime.utcnow() - timedelta(minutes=5)}),
            self.token(key="different-offline-test-key"), self.token(algorithm="HS384"), "not.a.session",
        ]
        for token in tokens:
            with self.subTest(token=token[:12]):
                response = self.protected(token)
                self.assertEqual(response.status_code, 403, response.text)
                self.assertEqual(self.statements, [])
        self.identify.assert_not_called()

    def test_missing_or_unreadable_expiration_is_a_controlled_authentication_error(self):
        tokens = [jwt.encode({"sub": str(self.user_id)}, self.settings.secret_key,
                             algorithm=self.settings.jwt_algorithm)]
        tokens.extend(self.token({"exp": value}) for value in (None, [], {}, float("inf"), float("nan")))
        for token in tokens:
            with self.subTest(token=token[:12]):
                response = self.protected(token)
                self.assertEqual(response.status_code, 403, response.text)
                self.assertEqual(self.statements, [])
        self.identify.assert_not_called()

    def test_inactive_account_cannot_log_in(self):
        self.db.get(User, self.user_id).is_active = False
        self.db.commit()
        response = self.client.post("/api/v1/auth/login", data={
            "username": "coach@example.com", "password": "synthetic-password",
        })
        self.assertEqual(response.status_code, 400, response.text)
        self.assertEqual(response.json(), {"detail": "Incorrect email or password"})

    def test_existing_session_loses_access_after_account_deactivation(self):
        token = self.token()
        self.assertEqual(self.protected(token).status_code, 200)
        self.identify.reset_mock()
        self.db.get(User, self.user_id).is_active = False
        self.db.commit()
        response = self.protected(token)
        self.assertEqual(response.status_code, 403, response.text)
        self.identify.assert_not_called()

    def test_deleted_account_does_not_keep_session_access(self):
        token = self.token()
        self.db.delete(self.db.get(User, self.user_id))
        self.db.commit()
        response = self.protected(token)
        self.assertEqual(response.status_code, 404, response.text)
        self.identify.assert_not_called()


if __name__ == "__main__":
    unittest.main()
