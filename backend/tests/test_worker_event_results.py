import copy
import unittest
from unittest.mock import Mock, patch

from tests.test_film_processing import ProcessingFixture
from app.models import GameUpload, ShotEvent
from app.schemas.worker_events import WorkerEventsResult
from app.services import shot_events


class WorkerEventResultTest(ProcessingFixture):
    def setUp(self):
        super().setUp()
        self.event = {"type": "shot", "t": 12.0, "team": "valley", "shot_type": "fg2",
                      "made": True, "confidence": 0.8, "detail": {"court_x": 1, "court_y": 2}}
        upload = self.db.get(GameUpload, self.upload_id)
        shot_events.load_events(self.db, upload, {"events": [self.event]})
        upload.events_status = "running"
        upload.events_job_id = "current-call"
        self.db.commit()
        self.previous_id = self.db.query(ShotEvent).one().id

    def collect(self, result):
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id:
            from_id.return_value.get.return_value = result
            self.service().refresh_events(self.upload_id)
        self.db.expire_all()
        return self.db.get(GameUpload, self.upload_id)

    def assert_rejected(self, result):
        previous_info = copy.deepcopy(self.db.get(GameUpload, self.upload_id).events_info)
        upload = self.collect(result)
        self.assertEqual(upload.events_status, "error")
        self.assertEqual(upload.events_error, "The event step returned invalid data. Please retry processing.")
        self.assertIsNone(upload.events_job_id)
        self.assertEqual(upload.events_url, "r2://aim-film/old.events.json")
        self.assertEqual(upload.events_info, previous_info)
        self.assertEqual([(event.id, event.t, event.made) for event in self.db.query(ShotEvent)],
                         [(self.previous_id, 12.0, True)])

    def test_missing_events_does_not_erase_existing_drafts(self):
        self.assert_rejected({"events_key": "game.tracks.events.json"})

    def test_duplicate_shots_do_not_replace_prior_results_with_double_points(self):
        self.assert_rejected({"events_key": "game.tracks.events.json",
                              "events": [self.event, copy.deepcopy(self.event)]})

    def test_duplicate_plays_are_rejected_before_publication(self):
        play = {"type": "oreb", "t": 20, "team": "valley", "confidence": 0.8}
        self.assert_rejected({"events_key": "game.tracks.events.json", "events": [play, dict(play)]})

    def test_legacy_implicit_shot_type_cannot_bypass_duplicate_check(self):
        implicit = {key: value for key, value in self.event.items() if key != "type"}
        self.assert_rejected({"events_key": "game.tracks.events.json", "events": [self.event, implicit]})

    def test_direct_loader_rejects_duplicate_identity_before_mutations(self):
        upload = self.db.get(GameUpload, self.upload_id)
        previous_info = copy.deepcopy(upload.events_info)
        with self.assertRaises(ValueError):
            shot_events.load_events(self.db, upload, {"events": [self.event, dict(self.event, made=False)]})
        self.assertEqual(list(self.db.deleted), [])
        self.assertEqual(list(self.db.new), [])
        self.assertEqual(upload.events_info, previous_info)
        self.assertEqual(self.db.query(ShotEvent).one().id, self.previous_id)

    def test_coincident_events_with_distinct_type_team_or_time_remain_valid(self):
        events = [self.event, dict(self.event, team="opponent"), dict(self.event, t=12.01),
                  {"type": "oreb", "t": 12, "team": "valley", "confidence": 0.8},
                  {"type": "to", "t": 12, "team": "valley", "confidence": 0.8}]
        upload = self.collect({"events_key": "game.tracks.events.json", "events": events})
        self.assertEqual(upload.events_status, "done")
        self.assertEqual(self.db.query(ShotEvent).count(), len(events))

    def test_unserializable_metadata_terminates_invalid_completed_job(self):
        for field, value in (("window", {"bad": {1, 2}}), ("votes", object()),
                             ("possession", {"bad": float("nan")})):
            with self.subTest(field=field):
                self.db.rollback()
                upload = self.db.get(GameUpload, self.upload_id)
                upload.events_status = "running"
                upload.events_job_id = "current-call"
                self.db.commit()
                self.assert_rejected({"events_key": "game.tracks.events.json", "events": [self.event],
                                      field: value})
                with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id:
                    self.service().refresh_events(self.upload_id)
                from_id.assert_not_called()

    def test_unserializable_event_evidence_does_not_replace_prior_results(self):
        for field, value in (("parts", {"trajectory": object()}), ("rim", [float("inf"), 2, 3, 4]),
                             ("detail", {"court_x": 1, "unused": {1, 2}})):
            with self.subTest(field=field):
                self.db.rollback()
                upload = self.db.get(GameUpload, self.upload_id)
                upload.events_status = "running"
                upload.events_job_id = "current-call"
                self.db.commit()
                self.assert_rejected({"events_key": "game.tracks.events.json",
                                      "events": [{**self.event, field: value}]})

    def test_direct_loader_rejects_invalid_json_before_mutations(self):
        circular = {}
        circular["self"] = circular
        upload = self.db.get(GameUpload, self.upload_id)
        previous_info = copy.deepcopy(upload.events_info)
        for value in ({"bad": float("-inf")}, {"bad": object()}, circular):
            with self.subTest(value_type=type(value).__name__):
                self.db.rollback()
                upload = self.db.get(GameUpload, self.upload_id)
                with self.assertRaises(ValueError):
                    shot_events.load_events(self.db, upload, {"events": [self.event], "window": value})
                self.assertEqual(list(self.db.deleted), [])
                self.assertEqual(list(self.db.new), [])
                self.assertEqual(upload.events_info, previous_info)
                self.assertEqual(self.db.query(ShotEvent).one().id, self.previous_id)

    def test_valid_json_metadata_and_evidence_are_preserved(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.events_info = {}
        self.db.commit()
        detail = {"court_x": 1, "court_y": 2, "extra": [True, None, "synthetic"]}
        parts = {"trajectory": 0.8}
        rim = [1, 2, 3, 4]
        window = {"start": 0, "end": 20, "extra": [False, None]}
        upload = self.collect({"version": 5, "events_key": "game.tracks.events.json", "window": window,
                               "events": [{**self.event, "point_value_source": "model", "parts": parts,
                                           "rim": rim, "detail": detail}]})
        self.assertEqual(upload.events_status, "done")
        self.assertEqual(upload.events_info["window"], window)
        event = self.db.query(ShotEvent).one()
        self.assertEqual(event.original["parts"], parts)
        self.assertEqual(event.original["detail"], detail)
        self.assertEqual(event.rim, rim)

    def test_oversized_player_number_terminates_invalid_completed_job(self):
        for number in (2 ** 63, -(2 ** 63) - 1, 2 ** 31, -(2 ** 31) - 1):
            with self.subTest(player_number=number):
                self.db.rollback()
                upload = self.db.get(GameUpload, self.upload_id)
                upload.events_status = "running"
                upload.events_job_id = "current-call"
                self.db.commit()
                self.assert_rejected({"version": 5, "events_key": "game.tracks.events.json", "events": [
                    {**self.event, "point_value_source": "model", "player_number": number},
                ]})
                with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id:
                    self.service().refresh_events(self.upload_id)
                from_id.assert_not_called()

    def test_normal_player_number_publishes_completed_job(self):
        upload = self.collect({"version": 5, "events_key": "game.tracks.events.json", "events": [
            {**self.event, "point_value_source": "model", "player_number": 23},
        ]})
        self.assertEqual(upload.events_status, "done")
        self.assertIsNone(upload.events_job_id)
        self.assertEqual(self.db.query(ShotEvent).one().player_number, 23)

    def test_direct_loader_rejects_unstorable_number_before_replacing_drafts(self):
        upload = self.db.get(GameUpload, self.upload_id)
        previous_info = copy.deepcopy(upload.events_info)
        with self.assertRaises(ValueError):
            shot_events.load_events(self.db, upload, {"events": [
                self.event, {**self.event, "t": 20, "player_number": 2 ** 63},
            ]})
        self.assertEqual(list(self.db.deleted), [])
        self.assertEqual(list(self.db.new), [])
        self.assertEqual(upload.events_info, previous_info)
        self.assertEqual(self.db.query(ShotEvent).one().id, self.previous_id)

    def test_event_artifact_must_match_current_tracks(self):
        for key in ("foreign.tracks.events.json", "game.tracks-other-model.events.json",
                    "game.tracks.json"):
            with self.subTest(key=key):
                upload = self.db.get(GameUpload, self.upload_id)
                upload.events_status = "running"
                upload.events_job_id = "current-call"
                self.db.commit()
                self.assert_rejected({"events_key": key, "events": [self.event]})

    def test_missing_source_tracks_fails_closed(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.tracks_url = None
        self.db.commit()
        self.assert_rejected({"events_key": "game.tracks.events.json", "events": [self.event]})

    def test_wrong_source_film_cannot_replace_existing_events(self):
        self.assert_rejected({"events_key": "game.tracks.events.json", "film_key": "foreign.mp4",
                              "events": [self.event]})

    def test_original_source_film_remains_compatible(self):
        upload = self.collect({"events_key": "game.tracks.events.json", "film_key": "game.mp4",
                               "events": [self.event]})
        self.assertEqual(upload.events_status, "done")

    def test_owned_proxy_source_remains_compatible(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.proxy_url = "r2://aim-film/game.proxy-720p.mp4"
        self.db.commit()
        result = self.collect({"events_key": "game.tracks.events.json", "film_key": "game.proxy-720p.mp4",
                               "events": [self.event]})
        self.assertEqual(result.events_status, "done")

    def test_no_film_result_remains_compatible(self):
        upload = self.collect({"events_key": "game.tracks.events.json", "film_key": None,
                               "events": [self.event]})
        self.assertEqual(upload.events_status, "done")

    def test_compressed_and_legacy_tracks_contracts_remain_compatible(self):
        for tracks, events in (("team/game.tracks-v2.json.gz", "team/game.tracks-v2.events.json"),
                               ("team/game.tracks.json", "team/game.tracks.events.json")):
            with self.subTest(tracks=tracks):
                WorkerEventsResult.model_validate({"events_key": events, "events": []},
                                                  context={"tracks_key": tracks})

    def test_collector_uses_refreshed_tracks_reference(self):
        cached = self.db.get(GameUpload, self.upload_id)
        self.db.refresh(cached)
        with self.Session() as other:
            current = other.get(GameUpload, self.upload_id)
            current.tracks_url = "r2://aim-film/team/game.tracks-v2.json.gz"
            other.commit()
        upload = self.collect({"events_key": "team/game.tracks-v2.events.json", "events": [self.event]})
        self.assertEqual(upload.events_status, "done")

    def test_out_of_film_event_does_not_replace_existing_drafts(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.duration_seconds = 60
        self.db.commit()
        self.assert_rejected({"events_key": "game.tracks.events.json",
                              "events": [self.event, {**self.event, "t": 600.0}]})

    def test_direct_loader_rejects_out_of_film_event_before_mutation(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.duration_seconds = 60
        self.db.commit()
        previous_info = copy.deepcopy(upload.events_info)
        with self.assertRaises(ValueError):
            shot_events.load_events(self.db, upload, {"events": [{**self.event, "t": 600.0}]})
        self.assertEqual(list(self.db.deleted), [])
        self.assertEqual(list(self.db.new), [])
        self.assertEqual(upload.events_info, previous_info)

    def test_subsecond_tail_remains_compatible_with_integer_duration(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.duration_seconds = 60
        self.db.commit()
        result = self.collect({"events_key": "game.tracks.events.json",
                               "events": [{**self.event, "t": 60.9}]})
        self.assertEqual(result.events_status, "done")
        self.assertEqual(self.db.query(ShotEvent).one().t, 60.9)

    def test_unknown_duration_does_not_invent_a_time_limit(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.duration_seconds = None
        self.db.commit()
        result = self.collect({"events_key": "game.tracks.events.json",
                               "events": [{**self.event, "t": 600.0}]})
        self.assertEqual(result.events_status, "done")

    def test_out_of_film_shown_and_hidden_plays_are_rejected(self):
        for kind in ("oreb", "dreb", "to", "ast", "stl"):
            with self.subTest(kind=kind):
                upload = self.db.get(GameUpload, self.upload_id)
                upload.duration_seconds = 60
                upload.events_status = "running"
                upload.events_job_id = "current-call"
                self.db.commit()
                self.assert_rejected({"events_key": "game.tracks.events.json", "events": [
                    {"type": kind, "t": 600, "team": "opponent", "confidence": 0.5}]})

    def test_duration_rounding_allowance_is_bounded(self):
        upload = self.db.get(GameUpload, self.upload_id)
        upload.duration_seconds = 60
        shot_events.validate_event_time(upload, 0.0)
        shot_events.validate_event_time(upload, 60.9)
        shot_events.validate_event_time(upload, 61.0)
        with self.assertRaises(ValueError):
            shot_events.validate_event_time(upload, 61.0001)
        for duration in (None, 0):
            upload.duration_seconds = duration
            shot_events.validate_event_time(upload, 600.0)

    def test_nonlist_events_fail_without_mutating_drafts(self):
        self.assert_rejected({"events_key": "game.tracks.events.json", "events": {}})

    def test_missing_transport_result_is_recorded_as_failed(self):
        self.assert_rejected(None)

    def test_invalid_later_event_does_not_partially_replace_drafts(self):
        self.assert_rejected({"events_key": "game.tracks.events.json", "events": [self.event, {"t": 20}]})

    def test_missing_result_key_does_not_mutate_drafts(self):
        self.assert_rejected({"events": [self.event]})

    def test_invalid_calls_cannot_be_published_as_ready(self):
        variants = ({"t": float("nan")}, {"t": -1}, {"confidence": float("inf")},
                    {"confidence": 1.1}, {"team": "unknown"}, {"shot_type": "unknown"},
                    {"made": "false"}, {"type": "unknown"}, {"type": "oreb"}, {"t": True},
                    {"detail": {"court_x": float("nan")}}, {"detail": []})
        for change in variants:
            with self.subTest(change=change):
                self.db.rollback()
                upload = self.db.get(GameUpload, self.upload_id)
                upload.events_status = "running"
                upload.events_job_id = "current-call"
                self.db.commit()
                self.assert_rejected({"events_key": "game.tracks.events.json",
                                      "events": [{**self.event, **change}]})

    def test_direct_loader_validates_before_staging_any_changes(self):
        upload = self.db.get(GameUpload, self.upload_id)
        previous_info = copy.deepcopy(upload.events_info)
        with self.assertRaises(ValueError):
            shot_events.load_events(self.db, upload, {"events": [self.event, {"t": 20}]})
        self.assertEqual(list(self.db.deleted), [])
        self.assertEqual(list(self.db.new), [])
        self.assertEqual(upload.events_info, previous_info)

    def test_successful_empty_result_remains_a_valid_zero(self):
        upload = self.collect({"events_key": "game.tracks.events.json", "events": []})
        self.assertEqual(upload.events_status, "done")
        self.assertEqual(self.db.query(ShotEvent).count(), 0)

    def test_valid_shots_plays_and_hidden_events_remain_compatible(self):
        events = [self.event]
        for kind in ("oreb", "dreb", "to", "ast", "stl"):
            events.append({"type": kind, "t": 15, "team": "opponent", "shot_type": "none",
                           "made": False, "confidence": 0.5})
        upload = self.collect({"events_key": "game.tracks.events.json", "events": events})
        self.assertEqual(upload.events_status, "done")
        self.assertEqual(self.db.query(ShotEvent).count(), 6)

    def test_legacy_shot_and_unused_play_fields_remain_compatible(self):
        shot = {key: value for key, value in self.event.items() if key != "type"}
        rebound = {"type": "oreb", "t": 15, "team": "opponent", "confidence": 0.5}
        upload = self.collect({"events_key": "game.tracks.events.json", "events": [shot, rebound]})
        self.assertEqual(upload.events_status, "done")
        rows = self.db.query(ShotEvent).order_by(ShotEvent.t).all()
        self.assertEqual([(row.type, row.shot_type, row.made) for row in rows],
                         [("shot", "fg2", True), ("oreb", "none", False)])

    def test_invalid_result_does_not_block_other_films_in_poll_batch(self):
        current = self.db.get(GameUpload, self.upload_id)
        second = GameUpload(team_id=current.team_id, title="Second film", storage_url="r2://aim-film/second.mp4",
                            tracks_url="r2://aim-film/second.tracks.json",
                            status="ready", events_status="running", events_job_id="second-call")
        self.db.add(second)
        self.db.commit()
        second_id = second.id
        results = {"current-call": {"events_key": "invalid.events.json", "events": [None]},
                   "second-call": {"events_key": "second.tracks.events.json", "events": [self.event]}}
        with patch("app.services.film_import.refresh_pending_imports"), patch(
                "app.services.film_processing.modal.FunctionCall.from_id") as from_id:
            from_id.side_effect = lambda job_id: Mock(get=Mock(return_value=results[job_id]))
            self.service().refresh_pending()
        self.db.expire_all()
        self.assertEqual(self.db.get(GameUpload, self.upload_id).events_status, "error")
        self.assertEqual(self.db.get(GameUpload, second_id).events_status, "done")
        self.assertEqual(self.db.query(ShotEvent).filter(ShotEvent.upload_id == second_id).count(), 1)

    def test_out_of_film_result_does_not_block_other_films_in_poll_batch(self):
        current = self.db.get(GameUpload, self.upload_id)
        current.duration_seconds = 60
        second = GameUpload(team_id=current.team_id, title="Second film", storage_url="r2://aim-film/second.mp4",
                            tracks_url="r2://aim-film/second.tracks.json",
                            status="ready", events_status="running", events_job_id="second-call",
                            duration_seconds=60)
        self.db.add(second)
        self.db.commit()
        second_id = second.id
        results = {"current-call": {"events_key": "game.tracks.events.json", "events": [{**self.event, "t": 600}]},
                   "second-call": {"events_key": "second.tracks.events.json", "events": [self.event]}}
        with patch("app.services.film_import.refresh_pending_imports"), patch(
                "app.services.film_processing.modal.FunctionCall.from_id") as from_id:
            from_id.side_effect = lambda job_id: Mock(get=Mock(return_value=results[job_id]))
            self.service().refresh_pending()
        self.db.expire_all()
        self.assertEqual(self.db.get(GameUpload, self.upload_id).events_status, "error")
        self.assertEqual(self.db.get(GameUpload, second_id).events_status, "done")
        self.assertEqual(self.db.query(ShotEvent).filter(ShotEvent.upload_id == self.upload_id).one().id,
                         self.previous_id)


if __name__ == "__main__":
    unittest.main()
