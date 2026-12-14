"""Synthetic worker metadata tests; no Modal imports or film decoding."""

import ast
import copy
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


def worker_functions():
    path = Path(__file__).with_name("film_worker.py")
    tree = ast.parse(path.read_text(), filename=str(path))
    names = {"_probe", "_run", "_make_proxy", "_detect_players"}
    nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    namespace = dict(Path=Path, json=json, math=math, os=os, subprocess=subprocess,
                     tempfile=tempfile, time=time, PROXY_HEIGHT=720, KEYFRAME_INTERVAL=60,
                     MODEL_RUN="synthetic", MODEL_VERSION="synthetic-model")
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return namespace


class FilmProbeTest(unittest.TestCase):
    def setUp(self):
        self.worker = worker_functions()
        self.metadata = {"format": {"duration": "123.75"}, "streams": [
            {"codec_type": "video", "width": 1920, "height": 1080},
            {"codec_type": "audio"},
        ]}

    def probe(self, metadata, restricted=False):
        with patch.object(subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(metadata))) as run:
            result = self.worker["_probe"](Path("synthetic.mp4"), restricted=restricted)
        return result, run.call_args

    def test_valid_metadata_preserves_fractional_duration_dimensions_and_audio(self):
        result, unused = self.probe(self.metadata)
        self.assertEqual(result, {"duration": 123.75, "width": 1920, "height": 1080, "has_audio": True})

    def test_valid_silent_video_and_numeric_duration(self):
        self.metadata["format"]["duration"] = 0.125
        self.metadata["streams"].pop()
        result, unused = self.probe(self.metadata)
        self.assertEqual(result["duration"], 0.125)
        self.assertFalse(result["has_audio"])

    def test_nonpositive_nonfinite_boolean_and_missing_duration_are_rejected(self):
        for duration in ("nan", "NaN", "inf", "-inf", "1e309", "0", "-1", 0, -1, True, False, None, "N/A"):
            with self.subTest(duration=duration):
                metadata = copy.deepcopy(self.metadata)
                metadata["format"]["duration"] = duration
                with self.assertRaises(ValueError):
                    self.probe(metadata)

    def test_invalid_dimensions_are_rejected_before_decoding(self):
        for field in ("width", "height"):
            for value in (0, -1, None, True, False, 1920.5, "1920", float("nan"), float("inf")):
                with self.subTest(field=field, value=value):
                    metadata = copy.deepcopy(self.metadata)
                    metadata["streams"][0][field] = value
                    with self.assertRaises(ValueError):
                        self.probe(metadata)

    def test_audio_only_input_is_not_video_metadata(self):
        self.metadata["streams"] = [{"codec_type": "audio"}]
        with self.assertRaises(ValueError):
            self.probe(self.metadata)

    def test_malformed_root_format_and_streams_are_rejected(self):
        fixtures = [None, [], {}, {"format": None, "streams": []},
                    {"format": [], "streams": []}, {"format": {}, "streams": None},
                    {"format": {"duration": "1"}, "streams": "video"},
                    {"format": {"duration": "1"}, "streams": [None]}]
        for metadata in fixtures:
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                self.probe(metadata)

    def test_restricted_probe_retains_container_and_protocol_allowlist(self):
        unused, call = self.probe(self.metadata, restricted=True)
        arguments = call.args[0]
        self.assertEqual(arguments[arguments.index("-protocol_whitelist") + 1], "file")
        self.assertEqual(arguments[arguments.index("-format_whitelist") + 1], "mov")
        self.assertTrue(call.kwargs["check"])
        self.assertEqual(call.kwargs["timeout"], 120)

    def test_unrestricted_probe_has_a_bounded_timeout(self):
        unused, call = self.probe(self.metadata)
        self.assertEqual(call.kwargs["timeout"], 120)

    def test_ffprobe_failure_propagates_without_replacement_metadata(self):
        for error in (subprocess.CalledProcessError(1, "ffprobe"), subprocess.TimeoutExpired("ffprobe", 120)):
            with self.subTest(error=type(error).__name__), patch.object(subprocess, "run", side_effect=error):
                with self.assertRaises(type(error)):
                    self.worker["_probe"](Path("synthetic.mp4"))

    def run_proxy(self, metadata):
        storage = Mock()
        runs = []
        self.storage = storage
        self.encodes = runs

        def encode(arguments):
            runs.append(arguments)
            Path(arguments[-1]).write_bytes(b"synthetic-output")

        self.worker["_r2"] = lambda: storage
        self.worker["_run"] = encode
        with patch.dict(os.environ, {"R2_BUCKET": "synthetic-bucket"}), \
                patch.object(subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(metadata))):
            result = self.worker["_make_proxy"]("teams/3/film/synthetic.mp4")
        return result, storage, runs

    def test_nonfinite_duration_cannot_reach_proxy_publication(self):
        self.metadata["format"]["duration"] = "nan"
        with self.assertRaises(ValueError):
            self.run_proxy(self.metadata)
        self.assertEqual(self.encodes, [])
        self.storage.upload_file.assert_not_called()

    def test_invalid_dimensions_cannot_reach_proxy_publication(self):
        self.metadata["streams"][0]["width"] = None
        with self.assertRaises(ValueError):
            self.run_proxy(self.metadata)
        self.assertEqual(self.encodes, [])
        self.storage.upload_file.assert_not_called()

    def test_valid_proxy_retains_existing_encoding_and_publication(self):
        result, storage, runs = self.run_proxy(self.metadata)
        self.assertEqual(result["duration_seconds"], 123.75)
        self.assertEqual(result["source_width"], 1920)
        self.assertEqual(result["source_height"], 1080)
        self.assertEqual(storage.upload_file.call_count, 2)
        self.assertEqual(len(runs), 2)
        self.assertIn("scale=-2:720", runs[0])
        self.assertIn("aac", runs[0])
        self.assertIn("12.375", runs[1])

    def test_invalid_metadata_cannot_reach_detector_or_track_publication(self):
        invalid = []
        for field in ("width", "height"):
            metadata = copy.deepcopy(self.metadata)
            metadata["streams"][0][field] = None
            invalid.append(metadata)
        for duration in ("nan", "0", "-1"):
            metadata = copy.deepcopy(self.metadata)
            metadata["format"]["duration"] = duration
            invalid.append(metadata)
        for metadata in invalid:
            with self.subTest(metadata=metadata):
                detector = Mock(return_value={"frames": [[0.0, []]], "tracks": {}})
                storage = Mock()
                self.worker["_r2"] = lambda: storage
                with patch.dict(os.environ, {"R2_BUCKET": "synthetic-bucket"}), \
                        patch.dict(sys.modules, {"vision": SimpleNamespace(detect_and_track=detector)}), \
                        patch.object(sys, "path", list(sys.path)), \
                        patch.object(subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(metadata))):
                    with self.assertRaises(ValueError):
                        self.worker["_detect_players"]("teams/3/film/synthetic.mp4")
                detector.assert_not_called()
                storage.upload_file.assert_not_called()

    def test_valid_metadata_reaches_detector_without_reinterpretation(self):
        detector = Mock(return_value={"frames": [[0.0, []]], "tracks": {}})
        storage = Mock()
        self.worker["_r2"] = lambda: storage
        with patch.dict(os.environ, {"R2_BUCKET": "synthetic-bucket"}), \
                patch.dict(sys.modules, {"vision": SimpleNamespace(detect_and_track=detector)}), \
                patch.object(sys, "path", list(sys.path)), \
                patch.object(subprocess, "run", return_value=SimpleNamespace(stdout=json.dumps(self.metadata))):
            result = self.worker["_detect_players"]("teams/3/film/synthetic.mp4")
        self.assertEqual(detector.call_args.args[1], {
            "duration": 123.75, "width": 1920, "height": 1080, "has_audio": True,
        })
        self.assertEqual(result["frames"], 1)
        storage.upload_file.assert_called_once()


if __name__ == "__main__":
    unittest.main()
