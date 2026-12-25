import hashlib
import json
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.v1.routes import film
from app.models import Base, Game, GameUpload, Team, TeamMembership, User
from app.models.film_upload_request import FilmUploadRequest
from app.services import film_import


class ImportGameSelectionTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine, autoflush=False)()
        self.addCleanup(self.db.close)
        self.user = User(email='coach@example.invalid', hashed_password='unused')
        self.team = Team(name='Local')
        self.other = Team(name='Other')
        self.db.add_all([self.user, self.team, self.other])
        self.db.flush()
        self.games = [Game(matchup='Repeated matchup', scheduled_at=datetime(2026, 1, day),
                           home_team_id=self.team.id if day == 1 else self.other.id,
                           away_team_id=self.other.id if day == 1 else self.team.id)
                      for day in (1, 2)]
        self.foreign = Game(matchup='Foreign', scheduled_at=datetime(2026, 1, 3), home_team_id=self.other.id)
        self.db.add_all([*self.games, self.foreign, TeamMembership(
            team_id=self.team.id, user_id=self.user.id, role='coach')])
        self.db.commit()
        app = FastAPI()
        app.include_router(film.router, prefix='/api/v1')
        app.dependency_overrides[deps.get_db_session] = lambda: self.db
        app.dependency_overrides[deps.get_current_user] = lambda: self.user
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.url = f'/api/v1/teams/{self.team.id}/film/import'
        self.payload = {'title': 'Repeated matchup', 'source_url': 'https://cdn.example.invalid/film.mp4',
                        'client_request_id': str(uuid4())}
        for target, value in [('check_import_available', self.payload['source_url']),
                              ('launch_import', None)]:
            patcher = patch.object(film, target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def post(self, **changes):
        return self.client.post(self.url, json={**self.payload, **changes})

    def test_home_and_away_selection_override_ambiguous_matching(self):
        for game in self.games:
            response = self.post(game_id=game.id, client_request_id=str(uuid4()))
            self.assertEqual(response.status_code, 202, response.text)
            self.assertEqual(response.json()['game_id'], game.id)
        self.assertIsNone(self.post().json()['game_id'])

    def test_foreign_and_missing_ids_are_indistinguishable_and_create_nothing(self):
        responses = [self.post(game_id=game_id) for game_id in (self.foreign.id, 99999)]
        self.assertEqual([response.status_code for response in responses], [404, 404])
        self.assertEqual(responses[0].json(), responses[1].json())
        self.assertEqual(self.db.query(GameUpload).count(), 0)
        self.assertEqual(self.db.query(FilmUploadRequest).count(), 0)

    def test_invalid_game_ids_are_rejected(self):
        for invalid in (True, '1', 1.5, 0, -1, [], {}):
            self.assertEqual(self.post(game_id=invalid).status_code, 422)

    def test_unkeyed_selection_and_membership_are_enforced(self):
        self.assertEqual(self.post(game_id=self.foreign.id, client_request_id=None).status_code, 404)
        response = self.post(game_id=self.games[1].id, client_request_id=None)
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()['game_id'], self.games[1].id)
        self.db.query(TeamMembership).delete()
        self.db.commit()
        self.assertEqual(self.post(game_id=self.games[1].id).status_code, 403)

    def test_optional_selection_retains_only_unique_same_team_matching(self):
        self.games[1].matchup = 'Different matchup'
        self.db.commit()
        response = self.post()
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()['game_id'], self.games[0].id)
        response = self.post(title='Foreign', client_request_id=str(uuid4()))
        self.assertEqual(response.status_code, 202, response.text)
        self.assertIsNone(response.json()['game_id'])

    def test_replay_identity_and_scope_validation_precede_replay(self):
        first = self.post(game_id=self.games[0].id)
        self.assertEqual(first.status_code, 202, first.text)
        self.assertEqual(self.post(game_id=self.games[0].id).json()['id'], first.json()['id'])
        self.assertEqual(self.post(game_id=self.games[1].id).status_code, 409)
        self.assertEqual(self.post().status_code, 409)
        self.games[0].home_team_id = self.other.id
        self.db.commit()
        self.assertEqual(self.post(game_id=self.games[0].id).status_code, 404)
        self.assertEqual(self.db.query(GameUpload).count(), 1)

    def test_legacy_fingerprint_and_null_replay_are_preserved(self):
        response = self.post()
        self.assertEqual(response.status_code, 202, response.text)
        legacy = {'kind': 'link_import', 'source_url': self.payload['source_url'],
                  'title': self.payload['title'], 'notes': None,
                  'valley_jersey': None, 'opponent_jersey': None}
        expected = hashlib.sha256(json.dumps(legacy, sort_keys=True, separators=(',', ':'),
                                             ensure_ascii=True).encode('utf-8')).hexdigest()
        self.assertEqual(self.db.query(FilmUploadRequest).one().fingerprint, expected)
        self.assertEqual(self.post(game_id=None).json()['id'], response.json()['id'])

    def test_replay_preserves_later_reassociation_or_unlink(self):
        first = self.post(game_id=self.games[0].id)
        self.assertEqual(first.status_code, 202, first.text)
        upload = self.db.get(GameUpload, first.json()['id'])
        for current_game_id in (self.games[1].id, None):
            upload.game_id = current_game_id
            self.db.commit()
            replay = self.post(game_id=self.games[0].id)
            self.assertEqual(replay.status_code, 202, replay.text)
            self.assertEqual(replay.json()['id'], upload.id)
            self.assertEqual(replay.json()['game_id'], current_game_id)
            self.assertEqual(self.post(game_id=self.games[1].id).status_code, 409)
            self.db.refresh(upload)
            self.assertEqual(upload.game_id, current_game_id)
        self.assertEqual(self.db.query(GameUpload).count(), 1)

    def test_worker_success_and_failure_preserve_selection_and_reservation(self):
        for succeeded in (True, False):
            response = self.post(game_id=self.games[1].id, client_request_id=str(uuid4()))
            upload = self.db.get(GameUpload, response.json()['id'])
            upload.import_job_id = 'isolated-job'
            self.db.commit()
            reservation = self.db.query(FilmUploadRequest).filter_by(upload_id=upload.id).one()
            fingerprint = reservation.fingerprint
            result = {'source_key': film.storage.key_from_storage_url(upload.storage_url),
                      'size_bytes': 100} if succeeded else {'error': 'failed'}
            with patch.object(film_import.modal.FunctionCall, 'from_id', return_value=SimpleNamespace(
                    get=Mock(return_value=result))), patch(
                    'app.services.film_processing.FilmProcessingService.start') as start:
                film_import.refresh_import(self.db, upload.id)
            self.db.refresh(upload)
            self.assertEqual(upload.game_id, self.games[1].id)
            self.assertEqual(upload.status, 'processing' if succeeded else 'error')
            self.assertEqual(reservation.fingerprint, fingerprint)
            self.assertEqual(start.call_count, int(succeeded))
