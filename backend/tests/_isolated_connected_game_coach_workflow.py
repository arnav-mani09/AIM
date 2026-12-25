from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from tests._isolated_film_import_game_selection import ImportGameSelectionTest
from app.api import deps
from app.api.v1.routes import film, games
from app.models import Game, GameCreationRequest, GameUpload, TeamMembership, User
from app.models.film_segment import FilmSegment
from app.models.film_upload_request import FilmUploadRequest
from app.models.shot_event import ShotEvent
from app.services import film_import


class ConnectedGameCoachWorkflowTest(ImportGameSelectionTest):
    def test_connected_game_replay_worker_and_coach_recovery(self):
        self.client.app.include_router(games.router, prefix='/api/v1')
        game_url = f'/api/v1/teams/{self.team.id}/games'
        payload = {'matchup': self.games[0].matchup,
                   'scheduled_at': '2026-01-10T12:00:00',
                   'client_request_id': str(uuid4())}
        baseline_games = self.db.query(Game).count()
        first = self.client.post(game_url, json=payload)
        self.assertEqual(first.status_code, 201, first.text)
        replay = self.client.post(game_url, json=payload)
        self.assertEqual(replay.status_code, 201, replay.text)
        self.assertEqual(first.json(), replay.json())
        selected_id = replay.json()['id']
        self.assertNotIn(selected_id, [game.id for game in self.games])
        self.assertEqual(self.db.query(Game).count(), baseline_games + 1)
        self.assertEqual(self.db.query(GameCreationRequest).count(), 1)

        def launch(db, upload, source_url):
            upload.import_job_id = 'synthetic-import-job'
            db.commit()

        with patch.object(film.storage, 'to_storage_url',
                          side_effect=lambda key: f'r2://synthetic/{key}'), patch.object(
                              film, 'launch_import', side_effect=launch) as launch_worker:
            imported = self.post(game_id=selected_id)
            self.assertEqual(imported.status_code, 202, imported.text)
            replay = self.post(game_id=selected_id)
        launch_worker.assert_called_once()
        self.assertEqual(replay.status_code, 202, replay.text)
        upload_id = imported.json()['id']
        self.assertEqual(replay.json()['id'], upload_id)
        self.assertEqual(replay.json()['game_id'], selected_id)
        self.assertEqual(self.db.query(GameUpload).count(), 1)
        self.assertEqual(self.db.query(FilmUploadRequest).count(), 1)
        self.assertEqual(self.post(game_id=self.games[1].id).status_code, 409)

        upload = self.db.get(GameUpload, upload_id)
        result = {'source_key': film.storage.key_from_storage_url(upload.storage_url),
                  'size_bytes': 100}
        worker_call = SimpleNamespace(get=Mock(return_value=result))
        with patch.object(film_import.modal.FunctionCall, 'from_id', return_value=worker_call), patch(
                'app.services.film_processing.FilmProcessingService.start') as start:
            film_import.refresh_import(self.db, upload_id)
        start.assert_called_once_with(upload_id)
        worker_call.get.assert_called_once_with(timeout=0)
        self.db.refresh(upload)
        self.assertEqual((upload.game_id, upload.status, upload.size_bytes),
                         (selected_id, 'processing', 100))

        retained = GameUpload(team_id=self.team.id, uploaded_by_id=self.user.id,
                              title='Previously retained unrelated film',
                              storage_url='r2://synthetic/retained.mp4', status='ready',
                              duration_seconds=60, events_info={'synthetic': 'retained'})
        self.db.add(retained)
        self.db.flush()
        self.db.add(FilmSegment(upload_id=retained.id, start_second=2, end_second=8,
                                label='Retained segment'))
        self.db.add(ShotEvent(upload_id=retained.id, type='shot', t=4, team='valley',
                              shot_type='fg2', made=True, confidence=0.8, status='confirmed'))
        self.db.commit()

        def retained_snapshot():
            self.db.expire_all()
            return {
                model.__tablename__: [
                    {column.name: getattr(row, column.name) for column in model.__table__.columns
                     if model is not GameUpload or column.name != 'game_id'}
                    for row in self.db.query(model).order_by(model.id)
                ] for model in (GameUpload, ShotEvent, FilmSegment)
            }

        before = retained_snapshot()
        recovery_url = f'/api/v1/teams/{self.team.id}/film/{retained.id}/game'
        with patch.object(film, '_refresh_processing', side_effect=AssertionError('No processing')), patch.object(
                film, '_process_upload_async', side_effect=AssertionError('No processing')):
            linked = self.client.patch(recovery_url, json={'game_id': selected_id})
            self.assertEqual(linked.status_code, 200, linked.text)
            self.assertEqual(linked.json()['game_id'], selected_id)
            self.assertEqual(linked.json()['game_scheduled_at'], first.json()['scheduled_at'])
            self.assertEqual(retained_snapshot(), before)

            membership = self.db.query(TeamMembership).filter_by(
                team_id=self.team.id, user_id=self.user.id).one()
            membership.role = 'member'
            outsider = User(email='outsider@example.invalid', hashed_password='unused')
            self.db.add(outsider)
            self.db.commit()
            for actor in (SimpleNamespace(id=self.user.id), SimpleNamespace(id=outsider.id)):
                self.client.app.dependency_overrides[deps.get_current_user] = lambda: actor
                denied = self.client.patch(recovery_url, json={'game_id': self.games[0].id})
                self.assertEqual(denied.status_code, 403, denied.text)
                self.assertEqual(retained_snapshot(), before)
                self.assertEqual(self.db.get(GameUpload, retained.id).game_id, selected_id)
        self.assertEqual(self.db.get(GameUpload, upload_id).game_id, selected_id)
        self.assertEqual(self.db.query(Game).count(), baseline_games + 1)
        self.assertEqual(self.db.query(GameUpload).count(), 2)
