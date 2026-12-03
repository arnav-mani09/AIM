"""CPU-only publication tests using actual worker functions isolated from Modal."""

import ast
import copy
import gzip
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


def worker_functions():
    path = Path(__file__).with_name("film_worker.py")
    tree = ast.parse(path.read_text(), filename=str(path))
    names = {"_detect_players", "_make_events"}
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    namespace = dict(Path=Path, json=json, os=os, tempfile=tempfile, time=time,
                     MODEL_RUN="synthetic", MODEL_VERSION="synthetic-model")
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return namespace


class ArtifactIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.worker = worker_functions()
        self.objects = {}
        self.paths = []
        self.r2 = Mock()
        self.r2.download_file.side_effect = self.download
        self.r2.upload_file.side_effect = self.upload
        self.r2.put_object.side_effect = self.put
        self.r2.get_object.side_effect = self.get
        self.worker["_r2"] = lambda: self.r2
        self.worker["_probe"] = Mock(return_value={"width": 40, "height": 20})
        self.worker["_find_film"] = Mock(return_value=None)
        self.document = {
            "frames": [[0.0, []]],
            "tracks": {"1": {"group": 0}, "2": {"group": "unsure"}},
        }
        self.detector = Mock(return_value=self.document)
        self.builder = Mock(side_effect=lambda *args: {
            "events": [{"type": "ast", "hidden": True}],
            "box_score": {},
            "play_coverage": {"rebounds": "unavailable", "turnovers": "unavailable"},
        })
        self.source = "team/game.mp4"
        self.tracks = "team/game.tracks-synthetic-model.json.gz"
        self.events = "team/game.tracks-synthetic-model.events.json"
        self.objects[self.tracks] = gzip.compress(json.dumps(self.document).encode())
        for patcher in (
            patch.dict(os.environ, {"R2_BUCKET": "synthetic-bucket"}),
            patch.dict(sys.modules, {
                "vision": SimpleNamespace(detect_and_track=self.detector),
                "shot_events": SimpleNamespace(build_events=self.builder),
            }),
            patch.object(sys, "path", list(sys.path)),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def download(self, bucket, key, destination):
        self.paths.append(Path(destination))
        Path(destination).write_bytes(key.encode())

    def upload(self, filename, bucket, key, **kwargs):
        self.objects[key] = Path(filename).read_bytes()

    def put(self, **kwargs):
        self.objects[kwargs["Key"]] = kwargs["Body"]

    def get(self, **kwargs):
        return {"Body": io.BytesIO(self.objects[kwargs["Key"]])}

    def detect(self, source=None):
        return self.worker["_detect_players"](source or self.source)

    def extract(self, film=None):
        return self.worker["_make_events"](self.tracks, "white", "blue", film)

    def assert_cleaned(self):
        self.assertTrue(self.paths)
        self.assertTrue(all(not path.parent.exists() for path in self.paths))

    def test_incomplete_detection_return_cannot_replace_prior_tracks(self):
        prior = self.objects[self.tracks]
        for missing in ("frames", "tracks", "group"):
            with self.subTest(missing=missing):
                self.objects[self.tracks] = prior
                document = copy.deepcopy(self.document)
                if missing == "group":
                    del document["tracks"]["1"][missing]
                else:
                    del document[missing]
                self.detector.return_value = document
                self.r2.upload_file.reset_mock()
                with self.assertRaises(KeyError):
                    self.detect()
                self.assertEqual(self.objects[self.tracks], prior)
                self.r2.upload_file.assert_not_called()
                self.assert_cleaned()

    def test_valid_detection_keeps_document_and_summary(self):
        result = self.detect()
        self.assertEqual(json.loads(gzip.decompress(self.objects[self.tracks])), self.document)
        self.assertEqual(result["tracks_key"], self.tracks)
        self.assertEqual((result["frames"], result["tracks"]), (1, 2))
        self.assertEqual(result["tracks_by_group"], {"0": 1, "1": 0, "unsure": 1})
        self.assertEqual(result["tracks_bytes"], len(self.objects[self.tracks]))
        self.assert_cleaned()

    def test_valid_observations_without_player_tracks_are_not_suppressed(self):
        self.document["tracks"] = {}
        result = self.detect()
        self.assertEqual(result["frames"], 1)
        self.assertEqual(result["tracks"], 0)
        self.assertEqual(result["tracks_by_group"], {"0": 0, "1": 0, "unsure": 0})
        self.assertEqual(json.loads(gzip.decompress(self.objects[self.tracks])), self.document)

    def test_detection_failure_then_other_source_has_fresh_temp_input(self):
        prior = self.objects[self.tracks]
        self.detector.side_effect = RuntimeError("synthetic partial inference failure")
        with self.assertRaises(RuntimeError):
            self.detect()
        self.r2.upload_file.assert_not_called()
        self.assertEqual(self.objects[self.tracks], prior)
        self.assert_cleaned()
        def detect_current_source(source, *args, **kwargs):
            self.assertEqual(source.read_bytes(), b"other/film.mov")
            return self.document

        self.detector.side_effect = detect_current_source
        result = self.detect("other/film.mov")
        self.assertNotEqual(self.paths[0].parent, self.paths[1].parent)
        self.assertEqual(result["tracks_key"], "other/film.tracks-synthetic-model.json.gz")
        self.r2.download_file.assert_called_with("synthetic-bucket", "other/film.mov", str(self.paths[-1]))
        self.assert_cleaned()

    def test_detection_download_or_probe_failure_does_not_publish(self):
        for stage in ("download", "probe"):
            with self.subTest(stage=stage):
                operation = self.r2.download_file if stage == "download" else self.worker["_probe"]
                operation.side_effect = RuntimeError("synthetic failure")
                with self.assertRaises(RuntimeError):
                    self.detect()
                self.detector.assert_not_called()
                self.r2.upload_file.assert_not_called()
                operation.side_effect = self.download if stage == "download" else None

    def test_detection_serialization_or_upload_failure_is_not_success(self):
        prior = self.objects[self.tracks]
        self.detector.return_value = self.document | {"not_json": object()}
        with self.assertRaises(TypeError):
            self.detect()
        self.r2.upload_file.assert_not_called()
        self.assertEqual(self.objects[self.tracks], prior)
        self.detector.return_value = self.document
        self.r2.upload_file.side_effect = RuntimeError("synthetic upload failure")
        with self.assertRaises(RuntimeError):
            self.detect()
        self.assert_cleaned()

    def test_event_failure_preserves_old_object_and_retry_has_fresh_film(self):
        self.objects[self.events] = b"prior valid events"
        self.builder.side_effect = RuntimeError("synthetic extraction failure")
        with self.assertRaises(RuntimeError):
            self.extract(self.source)
        self.r2.put_object.assert_not_called()
        self.assertEqual(self.objects[self.events], b"prior valid events")
        self.assert_cleaned()

        def build(doc, valley, opponent, video):
            self.assertEqual(Path(video).read_bytes(), b"other/authoritative.mov")
            return {"events": [], "box_score": {}}

        self.builder.side_effect = build
        result = self.extract("other/authoritative.mov")
        self.assertNotEqual(self.paths[0].parent, self.paths[1].parent)
        self.assertEqual(result["film_key"], "other/authoritative.mov")
        self.worker["_find_film"].assert_not_called()
        self.assert_cleaned()

    def test_partial_film_download_never_reaches_builder_or_rediscovery(self):
        def interrupted(bucket, key, destination):
            self.download(bucket, key, destination)
            raise RuntimeError("synthetic interrupted download")

        self.r2.download_file.side_effect = interrupted
        result = self.extract(self.source)
        self.assertIsNone(self.builder.call_args.args[3])
        self.assertIsNone(result["film_key"])
        self.worker["_find_film"].assert_not_called()
        self.assert_cleaned()

    def test_invalid_tracks_never_reach_builder_or_publication(self):
        for body in (b"not gzip", gzip.compress(b"not json")):
            with self.subTest(body=body):
                self.objects[self.tracks] = body
                with self.assertRaises((OSError, ValueError)):
                    self.extract(self.source)
                self.builder.assert_not_called()
                self.r2.download_file.assert_not_called()
                self.r2.put_object.assert_not_called()

    def test_partial_coverage_and_hidden_events_are_preserved(self):
        self.builder.side_effect = None
        self.builder.return_value = {
            "events": [{"type": kind, "hidden": True} for kind in ("ast", "stl")],
            "box_score": {},
            "play_coverage": {"rebounds": "unavailable", "turnovers": "unavailable"},
        }
        result = self.extract()
        stored = json.loads(self.objects[self.events])
        self.assertEqual(stored["events"], self.builder.return_value["events"])
        self.assertEqual(stored["play_coverage"], {
            "rebounds": "unavailable", "turnovers": "unavailable",
        })
        self.assertEqual(result["events_key"], self.events)
        self.assertIsNone(result["film_key"])

    def test_event_serialization_or_upload_failure_is_not_success(self):
        self.builder.side_effect = None
        self.builder.return_value = {"events": [object()]}
        with self.assertRaises(TypeError):
            self.extract()
        self.r2.put_object.assert_not_called()
        self.builder.return_value = {"events": [], "box_score": {}}
        self.r2.put_object.side_effect = RuntimeError("synthetic upload failure")
        with self.assertRaises(RuntimeError):
            self.extract()


if __name__ == "__main__":
    unittest.main()
