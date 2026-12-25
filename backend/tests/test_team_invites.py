"""Offline team invite boundaries and deterministic two-session joins."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import os
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SENTRY_DSN"] = ""
os.environ.setdefault("SECRET_KEY", "test-only")

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.api import deps
from app.api.v1.routes import teams
from app.core.security import create_access_token
from app.models import Base, Team, TeamInvite, TeamMembership, User
from app.schemas.team import TeamJoinRequest


class TeamInvitesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="aim-invite-test-")
        self.addCleanup(directory.cleanup)
        self.engine = create_engine(f"sqlite:///{directory.name}/invites.db", connect_args={"timeout": 5})
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as db:
            users = [User(email=f"invite-{index}@example.com", hashed_password="unused") for index in range(4)]
            db.add_all(users)
            db.flush()
            team = Team(name="Coach team", created_by_id=users[0].id)
            db.add(team)
            db.flush()
            db.add_all([TeamMembership(team_id=team.id, user_id=users[0].id, role="coach"),
                        TeamMembership(team_id=team.id, user_id=users[3].id, role="member")])
            db.commit()
            self.team_id = team.id
            self.user_ids = [user.id for user in users]
            self.tokens = [create_access_token(str(user.id)) for user in users]
        app = FastAPI()
        app.include_router(teams.router, prefix="/api/v1")

        def get_db():
            with self.Session() as db:
                yield db

        app.dependency_overrides[deps.get_db_session] = get_db
        self.client = TestClient(app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        guard = patch("socket.socket.connect", side_effect=AssertionError("Network forbidden"))
        guard.start()
        self.addCleanup(guard.stop)

    def headers(self, user=0):
        return {"Authorization": f"Bearer {self.tokens[user]}"}

    def invite(self, code="ABC_DEF", **overrides):
        with self.Session() as db:
            invite = TeamInvite(team_id=self.team_id, code=code, role="member", **overrides)
            db.add(invite)
            db.commit()
            return invite.id

    def create(self, payload, user=0):
        return self.client.post(f"/api/v1/teams/{self.team_id}/invites", json=payload, headers=self.headers(user))

    def join(self, code, user=1):
        return self.client.post("/api/v1/teams/join", json={"code": code}, headers=self.headers(user))

    def test_pasted_code_normalizes_outer_whitespace_and_case(self):
        self.invite()
        response = self.join(" \nabc_def\t ")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["team"]["id"], self.team_id)

    def test_invalid_codes_rejected_without_membership_changes(self):
        for code in ("", "   ", "A B", "X" * 129, "ＡＢＣ", "ABC/DEF"):
            with self.subTest(code=code):
                self.assertEqual(self.join(code).status_code, 422)
        with self.Session() as db:
            self.assertEqual(db.query(TeamMembership).count(), 2)

    def test_invalid_invite_roles_are_not_persisted(self):
        for role in ("owner", "superadmin", "", "Coach", 1):
            with self.subTest(role=role):
                self.assertEqual(self.create({"role": role}).status_code, 422)
        with self.Session() as db:
            self.assertEqual(db.query(TeamInvite).count(), 0)

    def test_invalid_usage_limits_are_rejected(self):
        for value in (0, -1, True, "2", 1.5, 2147483648):
            with self.subTest(value=value):
                self.assertEqual(self.create({"max_uses": value}).status_code, 422)

    def test_invalid_expirations_do_not_create_invites_or_return_server_errors(self):
        for value in (0, -1, True, "2", 1.5, 10 ** 30):
            with self.subTest(value=value):
                self.assertEqual(self.create({"expires_in_hours": value}).status_code, 422)
        with self.Session() as db:
            self.assertEqual(db.query(TeamInvite).count(), 0)

    def test_valid_optional_and_bounded_invites_still_work(self):
        for payload in ({}, {"role": None, "max_uses": None, "expires_in_hours": None},
                        {"role": "coach", "max_uses": 1, "expires_in_hours": 24},
                        {"role": "admin", "max_uses": 2147483647}):
            with self.subTest(payload=payload):
                response = self.create(payload)
                self.assertEqual(response.status_code, 201)
                self.assertEqual(response.json()["role"], payload.get("role") or "member")

    def test_non_coaches_cannot_create_invites(self):
        for user in (1, 3):
            with self.subTest(user=user):
                self.assertEqual(self.create({}, user).status_code, 403)

    def test_expired_inactive_and_exhausted_invites_keep_existing_responses(self):
        self.invite("EXPIRED", expires_at=datetime.utcnow() - timedelta(hours=1))
        self.invite("INACTIVE", is_active=False)
        self.invite("USED", max_uses=1, uses=1)
        for code, expected in (("EXPIRED", 400), ("INACTIVE", 404), ("USED", 400), ("MISSING", 404)):
            with self.subTest(code=code):
                self.assertEqual(self.join(code).status_code, expected)

    def test_repeated_existing_membership_does_not_spend_another_use(self):
        invite_id = self.invite()
        first, second = self.join("ABC_DEF"), self.join("ABC_DEF")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(first.json()["id"], second.json()["id"])
        with self.Session() as db:
            self.assertEqual(db.get(TeamInvite, invite_id).uses, 1)

    def test_retry_after_single_use_acceptance_returns_existing_membership(self):
        invite_id = self.invite(max_uses=1)
        first = self.join("ABC_DEF")
        retry = self.join("ABC_DEF")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(first.json()["id"], retry.json()["id"])
        self.assertEqual(self.join("ABC_DEF", user=2).status_code, 400)
        with self.Session() as db:
            self.assertEqual(db.get(TeamInvite, invite_id).uses, 1)

    def test_expiration_after_acceptance_preserves_retry_but_not_new_access(self):
        invite_id = self.invite()
        first = self.join("ABC_DEF")
        self.assertEqual(first.status_code, 201)
        with self.Session() as db:
            db.get(TeamInvite, invite_id).expires_at = datetime.utcnow() - timedelta(hours=1)
            db.commit()
        retry = self.join("ABC_DEF")
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(first.json()["id"], retry.json()["id"])
        self.assertEqual(self.join("ABC_DEF", user=2).status_code, 400)
        with self.Session() as db:
            self.assertEqual(db.get(TeamInvite, invite_id).uses, 1)

    def race(self, first_code, second_code, *, same_user=False):
        first_checked, second_reached = threading.Event(), threading.Event()

        def before(connection, cursor, statement, parameters, context, executemany):
            if (connection.info.get("invite_writer") == "second"
                    and statement.startswith("UPDATE team SET name=team.name")):
                second_reached.set()

        def after(connection, cursor, statement, parameters, context, executemany):
            if "FROM team_membership" not in statement:
                return
            if connection.info.get("invite_writer") == "second":
                second_reached.set()
            elif not first_checked.is_set():
                first_checked.set()
                self.assertTrue(second_reached.wait(5), "Second join never reached the shared boundary")

        for name, callback in (("before_cursor_execute", before), ("after_cursor_execute", after)):
            event.listen(self.engine, name, callback)
            self.addCleanup(event.remove, self.engine, name, callback)

        def join(role, code, user):
            with self.Session() as db:
                db.connection().info["invite_writer"] = role
                try:
                    membership = teams.join_team_by_code(TeamJoinRequest(code=code), db,
                                                         SimpleNamespace(id=self.user_ids[user]))
                    return 201, membership.id
                except HTTPException as error:
                    return error.status_code, None
                except Exception:
                    return 500, None

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(join, "first", first_code, 1)
            self.assertTrue(first_checked.wait(5), "First join never checked membership")
            second = executor.submit(join, "second", second_code, 1 if same_user else 2)
            return first.result(timeout=10), second.result(timeout=10)

    def test_last_use_cannot_admit_two_concurrent_coaches(self):
        invite_id = self.invite(max_uses=1)
        first, second = self.race("ABC_DEF", "ABC_DEF")
        self.assertEqual((first[0], second[0]), (201, 400))
        with self.Session() as db:
            self.assertEqual(db.get(TeamInvite, invite_id).uses, 1)
            self.assertEqual(db.query(TeamMembership).count(), 3)

    def test_same_user_joining_different_codes_keeps_one_membership(self):
        first_id = self.invite("FIRST")
        second_id = self.invite("SECOND")
        first, second = self.race("FIRST", "SECOND", same_user=True)
        self.assertEqual((first[0], second[0]), (201, 201))
        self.assertEqual(first[1], second[1])
        with self.Session() as db:
            self.assertEqual(db.get(TeamInvite, first_id).uses, 1)
            self.assertEqual(db.get(TeamInvite, second_id).uses, 0)
            self.assertEqual(db.query(TeamMembership).count(), 3)

    def test_concurrent_admissions_count_every_consumed_use(self):
        invite_id = self.invite(max_uses=2)
        first, second = self.race("ABC_DEF", "ABC_DEF")
        self.assertEqual((first[0], second[0]), (201, 201))
        self.assertNotEqual(first[1], second[1])
        with self.Session() as db:
            self.assertEqual(db.get(TeamInvite, invite_id).uses, 2)
            self.assertEqual(db.query(TeamMembership).count(), 4)

    def test_failed_membership_insert_rolls_back_invite_use(self):
        invite_id = self.invite(max_uses=1)

        def fail_insert(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO team_membership"):
                raise RuntimeError("Synthetic insert failure")

        event.listen(self.engine, "before_cursor_execute", fail_insert)
        try:
            self.assertEqual(self.join("ABC_DEF").status_code, 500)
        finally:
            event.remove(self.engine, "before_cursor_execute", fail_insert)
        with self.Session() as db:
            self.assertEqual(db.get(TeamInvite, invite_id).uses, 0)
            self.assertEqual(db.query(TeamMembership).count(), 2)
        self.assertEqual(self.join("ABC_DEF").status_code, 201)


if __name__ == "__main__":
    unittest.main()
