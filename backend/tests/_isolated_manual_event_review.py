import ast
import importlib.util
import inspect as python_inspect
import io
from pathlib import Path
import unittest
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from app.api.v1.routes import film
from app.models import GameUpload, ShotEvent
from app.services import shot_events
from tests._isolated_manual_event_requests import ManualEventRequestsTest


class ManualEventReviewTest(ManualEventRequestsTest):
    def test_mutation_routes_request_upload_lock(self):
        for route in (film.update_shot_event, film.add_shot_event,
                      film.add_play_event, film.swap_shot_event_teams):
            tree = ast.parse(python_inspect.getsource(route))
            calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                     and isinstance(node.func, ast.Name) and node.func.id == "_get_upload"]
            self.assertEqual(len(calls), 1, route.__name__)
            self.assertTrue(any(keyword.arg == "for_update" and isinstance(keyword.value, ast.Constant)
                                and keyword.value.value is True for keyword in calls[0].keywords))
        for service in (shot_events.load_events, shot_events.swap_teams):
            source = python_inspect.getsource(service)
            self.assertIn("populate_existing().with_for_update().one()", source)
            self.assertIn("filter(ShotEvent.upload_id == upload.id).populate_existing()", source)

    def test_distinct_swaps_and_replay_return_current_state(self):
        target = self.client.post(self.cases[1][0], json=self.cases[1][1]).json()["id"]
        url = self.base + "/events/swap-teams"
        first, second = ({"client_request_id": str(uuid4())} for unused in range(2))
        for body, expected in ((first, "opponent"), (second, "valley"),
                               (first, "valley"), (second, "valley")):
            response = self.client.post(url, json=body)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["events"][0]["team"], expected)
        with self.Session() as db:
            db.get(ShotEvent, target).t = 17
            db.commit()
        self.assertEqual(self.client.post(url, json=first).json()["events"][0]["t"], 17)
        for body in ({"swapkey": str(uuid4())}, {**first, "swapkey": str(uuid4())}):
            self.assertEqual(self.client.post(url, json=body).status_code, 422)
        with self.Session() as db:
            self.assertEqual(db.get(ShotEvent, target).team, "valley")

    def test_swap_refreshes_stale_upload_and_event_identity(self):
        target = self.client.post(self.cases[1][0], json=self.cases[1][1]).json()["id"]
        with self.Session() as stale:
            stale.expire_on_commit = False
            upload = stale.get(GameUpload, self.uploads[0])
            event = stale.get(ShotEvent, target)
            stale.commit()
            with self.Session() as writer:
                shot_events.swap_teams(writer, writer.get(GameUpload, upload.id), self.users[0])
                writer.commit()
            shot_events.swap_teams(stale, upload, self.users[0])
            stale.commit()
            self.assertEqual(event.team, "valley")
            self.assertFalse(upload.events_info["teams_swapped"])

    def test_worker_load_refreshes_review_and_duration(self):
        target = self.client.post(self.cases[1][0], json=self.cases[1][1]).json()["id"]
        with self.Session() as stale:
            stale.expire_on_commit = False
            upload = stale.get(GameUpload, self.uploads[0])
            event = stale.get(ShotEvent, target)
            stale.commit()
            with self.Session() as writer:
                writer.get(ShotEvent, target).t = 19
                writer.get(GameUpload, upload.id).duration_seconds = 20
                writer.commit()
            payload = {"events": [{"type": "shot", "t": 30, "team": "valley",
                                   "shot_type": "fg2", "made": True, "confidence": 0.8}]}
            with self.assertRaisesRegex(ValueError, "beyond"):
                shot_events.load_events(stale, upload, payload)
            stale.rollback()
            payload["events"][0]["t"] = 12
            self.assertEqual(shot_events.load_events(stale, upload, payload), 0)
            self.assertEqual(event.t, 19)


class ManualEventMigrationReviewTest(unittest.TestCase):
    def migration(self):
        path = Path(__file__).resolve().parents[1] / "alembic/versions/0022_manual_event_requests.py"
        spec = importlib.util.spec_from_file_location("manual_event_migration_review", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual((module.revision, module.down_revision), ("0022", "0021"))
        return module

    def test_actual_sqlite_upgrade_constraints_tombstones_and_downgrade(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        migration = self.migration()
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            for table in ("user", "team", "possession", "shot_event"):
                connection.exec_driver_sql(f'CREATE TABLE "{table}" (id INTEGER PRIMARY KEY)')
                connection.exec_driver_sql(f'INSERT INTO "{table}" VALUES (1), (2)')
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()
            schema = inspect(connection)
            self.assertEqual(schema.get_pk_constraint("manual_event_request")["constrained_columns"],
                             ["created_by_id", "team_id", "resource_id", "operation", "client_request_id"])
            self.assertEqual({tuple(item["column_names"]) for item in schema.get_unique_constraints("manual_event_request")},
                             {("possession_id",), ("event_id",)})
            self.assertEqual({(tuple(item["constrained_columns"]), item["referred_table"], item["options"]["ondelete"])
                              for item in schema.get_foreign_keys("manual_event_request")},
                             {(("created_by_id",), "user", "RESTRICT"), (("team_id",), "team", "RESTRICT"),
                              (("possession_id",), "possession", "SET NULL"), (("event_id",), "shot_event", "SET NULL")})
            insert = text("INSERT INTO manual_event_request VALUES (1,1,99,'add_film_shot',:key,'fingerprint',:possession,:event)")
            connection.execute(insert, {"key": "first", "possession": 1, "event": 1})
            for params in ({"key": "first", "possession": None, "event": None},
                           {"key": "second", "possession": 1, "event": None},
                           {"key": "second", "possession": None, "event": 1}):
                with self.assertRaises(IntegrityError), connection.begin_nested():
                    connection.execute(insert, params)
            for table in ("user", "team"):
                with self.assertRaises(IntegrityError), connection.begin_nested():
                    connection.exec_driver_sql(f'DELETE FROM "{table}" WHERE id=1')
            for table in ("possession", "shot_event"):
                connection.exec_driver_sql(f"DELETE FROM {table} WHERE id=1")
            self.assertEqual(connection.exec_driver_sql("SELECT possession_id,event_id FROM manual_event_request").one(), (None, None))
            with self.assertRaises(IntegrityError), connection.begin_nested():
                connection.execute(insert, {"key": "first", "possession": None, "event": None})
            connection.execute(insert, {"key": "second", "possession": None, "event": None})
            with Operations.context(MigrationContext.configure(connection)):
                migration.downgrade()
            self.assertNotIn("manual_event_request", inspect(connection).get_table_names())
            self.assertEqual(set(inspect(connection).get_table_names()), {"user", "team", "possession", "shot_event"})

    def test_postgresql_offline_upgrade_and_downgrade_ddl(self):
        output = io.StringIO()
        context = MigrationContext.configure(dialect_name="postgresql", opts={"as_sql": True, "output_buffer": output})
        with Operations.context(context):
            self.migration().upgrade()
            self.migration().downgrade()
        ddl = output.getvalue()
        self.assertIn("PRIMARY KEY (created_by_id, team_id, resource_id, operation, client_request_id)", ddl)
        for target in ("possession_id", "event_id"):
            self.assertIn(f"UNIQUE ({target})", ddl)
        self.assertEqual(ddl.count("ON DELETE SET NULL"), 2)
        self.assertEqual(ddl.count("ON DELETE RESTRICT"), 2)
        self.assertIn("DROP TABLE manual_event_request", ddl)
