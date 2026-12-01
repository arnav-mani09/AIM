import ast
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from tests.test_film_processing import ProcessingFixture
from app.models import FilmSegment, GameUpload, ShotEvent
from app.schemas.worker_processing import DetectionWorkerResult, ProxyWorkerResult


class WorkerProcessingResultTest(ProcessingFixture):
    proxy_result = {"proxy_key": "game.proxy-720p.mp4", "thumbnail_key": "game.thumb.jpg", "duration_seconds": 30.75}
    detection_result = {"tracks_key": "game.tracks-test-model.json.gz", "model": "test-model", "frames": 5, "tracks": 0}

    def setUp(self):
        super().setUp()
        self.db.add(ShotEvent(upload_id=self.upload_id, type="shot", t=12, team="valley", shot_type="fg2",
                              made=True, confidence=0.8, status="fixed"))
        self.db.commit()

    def prepare(self, stage):
        self.db.rollback()
        upload = self.db.get(GameUpload, self.upload_id)
        upload.status = "processing" if stage == "processing" else "ready"
        upload.proxy_url = "r2://aim-film/old.proxy.mp4"
        upload.thumbnail_url = "r2://aim-film/old.jpg"
        upload.duration_seconds = 42
        upload.tracks_url = "r2://aim-film/old.tracks.json"
        upload.detection_model = "old-model"
        upload.events_status = "done"
        upload.events_info = {"teams_swapped": True}
        if stage == "detection":
            upload.detection_status = "running"
        setattr(upload, f"{stage}_job_id", "current-call")
        self.db.commit()
        return upload

    def service(self, db=None):
        service = super().service(db)
        service.settings.detection_enabled = False
        service.settings.model_gateway_url = None
        return service

    def reject(self, stage, result):
        upload = self.prepare(stage)
        service = self.service()
        method = service.refresh if stage == "processing" else service.refresh_detection
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id, \
                patch.object(service, "start_detection") as detect, patch.object(service, "start_events") as events:
            from_id.return_value.get.return_value = result
            method(self.upload_id)
        self.db.refresh(upload)
        self.assertEqual(getattr(upload, "status" if stage == "processing" else "detection_status"), "error")
        self.assertEqual(getattr(upload, f"{stage}_error"),
                         "The film worker returned invalid data. Please retry processing."
                         if stage == "processing" else "Player detection returned invalid data. Please retry processing.")
        self.assertIsNone(getattr(upload, f"{stage}_job_id"))
        self.assertEqual((upload.proxy_url, upload.thumbnail_url, upload.duration_seconds),
                         ("r2://aim-film/old.proxy.mp4", "r2://aim-film/old.jpg", 42))
        self.assertEqual((upload.tracks_url, upload.detection_model), ("r2://aim-film/old.tracks.json", "old-model"))
        self.assertEqual(upload.events_status, "done")
        self.assertEqual(upload.events_info, {"teams_swapped": True})
        self.assertEqual(self.db.query(ShotEvent).one().status, "fixed")
        self.assertEqual(self.db.query(FilmSegment).count(), 0)
        detect.assert_not_called()
        events.assert_not_called()
        if stage == "detection":
            self.assertEqual(upload.status, "ready")

    def test_missing_proxy_fields_fail_before_publication(self):
        for result in (None, {}, {"proxy_key": "new.mp4"}):
            with self.subTest(result=result):
                self.reject("processing", result)

    def test_proxy_artifacts_must_belong_to_current_film(self):
        for change in ({"proxy_key": "foreign.proxy-720p.mp4"},
                       {"thumbnail_key": "foreign.thumb.jpg"},
                       {"proxy_key": "game.mp4"}):
            with self.subTest(change=change):
                self.reject("processing", {**self.proxy_result, **change})

    def test_detection_artifact_must_match_source_and_model(self):
        for key in ("foreign.tracks-test-model.json.gz", "game.tracks-other-model.json.gz",
                    "game.mp4"):
            with self.subTest(key=key):
                self.reject("detection", {**self.detection_result, "tracks_key": key})

    def test_missing_source_key_fails_closed(self):
        for stage, result in (("processing", self.proxy_result), ("detection", self.detection_result)):
            with self.subTest(stage=stage):
                upload = self.db.get(GameUpload, self.upload_id)
                upload.storage_url = "https://example.invalid/unbound.mp4"
                self.db.commit()
                self.reject(stage, result)

    def test_nested_dotted_source_keys_remain_compatible(self):
        for source in ("team/game.v2.MOV", "team.with.dot/game", "game.mp4"):
            with self.subTest(source=source):
                stem = source.rsplit(".", 1)[0]
                ProxyWorkerResult.model_validate(
                    {**self.proxy_result, "proxy_key": f"{stem}.proxy-720p.mp4",
                     "thumbnail_key": f"{stem}.thumb.jpg"}, context={"source_key": source})
                DetectionWorkerResult.model_validate(
                    {**self.detection_result, "tracks_key": f"{stem}.tracks-test-model.json.gz"},
                    context={"source_key": source})

    def test_invalid_proxy_duration_never_marks_film_ready(self):
        for duration in (None, 0, -1, True, "30", float("nan"), float("inf"), 2 ** 31):
            with self.subTest(duration=duration):
                self.reject("processing", {**self.proxy_result, "duration_seconds": duration})

    def test_invalid_proxy_object_keys_are_rejected(self):
        for field in ("proxy_key", "thumbnail_key"):
            for value in (None, "", "  ", 4):
                with self.subTest(field=field, value=value):
                    self.reject("processing", {**self.proxy_result, field: value})

    def test_missing_detection_fields_do_not_publish_tracks(self):
        for result in (None, {}, {"tracks_key": "new.tracks.json"},
                       {key: value for key, value in self.detection_result.items() if key != "frames"}):
            with self.subTest(result=result):
                self.reject("detection", result)

    def test_invalid_detection_counts_never_start_event_extraction(self):
        variants = ({"frames": 0}, {"frames": -1}, {"frames": True}, {"frames": "5"},
                    {"frames": 1.5}, {"tracks": -1}, {"tracks": True}, {"tracks": "0"})
        for change in variants:
            with self.subTest(change=change):
                self.reject("detection", {**self.detection_result, **change})

    def test_invalid_detection_key_and_model_are_rejected(self):
        for field in ("tracks_key", "model"):
            for value in (None, "", "  ", 4):
                with self.subTest(field=field, value=value):
                    self.reject("detection", {**self.detection_result, field: value})

    def test_valid_fractional_proxy_duration_and_extra_metadata_remain_compatible(self):
        upload = self.prepare("processing")
        service = self.service()
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id, \
                patch.object(service, "start_detection") as detect:
            from_id.return_value.get.return_value = {**self.proxy_result, "proxy_bytes": 100, "timings_seconds": {}}
            service.refresh(self.upload_id)
        self.assertEqual(upload.status, "ready")
        self.assertEqual(upload.duration_seconds, 30)
        self.assertTrue(upload.proxy_url.endswith("/game.proxy-720p.mp4"))
        detect.assert_called_once_with(self.upload_id)

    def test_observed_frames_with_no_tracks_are_not_confused_with_failed_decode(self):
        upload = self.prepare("detection")
        service = self.service()
        with patch("app.services.film_processing.modal.FunctionCall.from_id") as from_id, \
                patch.object(service, "start_events") as events:
            from_id.return_value.get.return_value = self.detection_result
            service.refresh_detection(self.upload_id)
        self.assertEqual(upload.detection_status, "done")
        self.assertEqual(upload.events_status, "pending")
        events.assert_called_once_with(self.upload_id)

    def test_invalid_proxy_job_handle_does_not_escape_collection(self):
        upload = self.prepare("processing")
        with patch("app.services.film_processing.modal.FunctionCall.from_id", side_effect=RuntimeError("worker unavailable")):
            self.service().refresh(self.upload_id)
        self.assertEqual(upload.status, "error")
        self.assertIsNone(upload.processing_job_id)

    def test_invalid_proxy_result_does_not_block_other_films(self):
        first = self.prepare("processing")
        second = GameUpload(team_id=first.team_id, title="Second film", storage_url="r2://aim-film/second.mp4",
                            status="processing", processing_job_id="second-call", detection_status="done")
        self.db.add(second)
        self.db.commit()
        second_id = second.id
        results = {"current-call": {"proxy_key": "invalid.mp4"}, "second-call": {
            **self.proxy_result, "proxy_key": "second.proxy-720p.mp4", "thumbnail_key": "second.thumb.jpg"}}
        with patch("app.services.film_import.refresh_pending_imports"), patch(
                "app.services.film_processing.modal.FunctionCall.from_id") as from_id:
            from_id.side_effect = lambda job_id: Mock(get=Mock(return_value=results[job_id]))
            self.service().refresh_pending()
        self.db.expire_all()
        self.assertEqual(self.db.get(GameUpload, self.upload_id).status, "error")
        self.assertEqual(self.db.get(GameUpload, second_id).status, "ready")

    def test_invalid_detection_result_does_not_block_other_films(self):
        first = self.prepare("detection")
        second = GameUpload(team_id=first.team_id, title="Second film", storage_url="r2://aim-film/second.mp4",
                            status="ready", detection_status="running", detection_job_id="second-call")
        self.db.add(second)
        self.db.commit()
        second_id = second.id
        results = {"current-call": {"tracks_key": "invalid.json"}, "second-call": {
            **self.detection_result, "tracks_key": "second.tracks-test-model.json.gz"}}

        def job(job_id):
            return Mock(get=Mock(side_effect=TimeoutError())) if job_id == "new-call" else Mock(
                get=Mock(return_value=results[job_id]))

        with patch("app.services.film_import.refresh_pending_imports"), patch(
                "app.services.film_processing.modal.FunctionCall.from_id", side_effect=job):
            self.service().refresh_pending()
        self.db.expire_all()
        self.assertEqual(self.db.get(GameUpload, self.upload_id).detection_status, "error")
        self.assertEqual(self.db.get(GameUpload, second_id).detection_status, "done")
        self.assertEqual(self.db.get(GameUpload, second_id).events_status, "running")
        self.function.spawn.assert_called_once_with("second.tracks-test-model.json.gz", None, None,
                                                    film_key="second.mp4", environment="development")

    def test_current_worker_function_bodies_emit_compatible_results(self):
        source = Path(__file__).resolve().parents[2] / "worker/film_worker.py"
        tree = ast.parse(source.read_text())
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                     and node.name in ("_make_proxy", "_detect_players")]
        self.assertEqual(len(functions), 2)
        storage = Mock()
        info = {"duration": 30.75, "width": 1280, "height": 720, "has_audio": False}
        namespace = {"Path": Path, "tempfile": tempfile, "time": time, "os": os, "json": json,
                     "_r2": lambda: storage, "_probe": lambda path: info,
                     "_run": lambda command: Path(command[-1]).write_bytes(b"synthetic encoded artifact"),
                     "PROXY_HEIGHT": 720, "KEYFRAME_INTERVAL": 60,
                     "MODEL_VERSION": "test-model", "MODEL_RUN": "fixture"}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), namespace)
        vision = SimpleNamespace(detect_and_track=Mock(return_value={"frames": [[0, []]], "tracks": {}}))
        with patch.dict(os.environ, {"R2_BUCKET": "synthetic-bucket"}), patch.dict(
                sys.modules, {"vision": vision}), patch.object(sys, "path", list(sys.path)):
            proxy = namespace["_make_proxy"]("synthetic/game.mp4")
            detection = namespace["_detect_players"]("synthetic/game.mp4")
        ProxyWorkerResult.model_validate(proxy, context={"source_key": "synthetic/game.mp4"})
        DetectionWorkerResult.model_validate(detection, context={"source_key": "synthetic/game.mp4"})
        self.assertEqual(detection["frames"], 1)
        self.assertEqual(detection["tracks"], 0)
        self.assertEqual(storage.upload_file.call_count, 3)


if __name__ == "__main__":
    unittest.main()
