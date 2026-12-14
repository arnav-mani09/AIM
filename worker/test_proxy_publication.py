"""Proxy/thumbnail publication with temporary synthetic outputs and fake storage."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from worker import test_film_probe as probe_tests


class ProxyPublicationTest(unittest.TestCase):
    def run_proxy(self, actions):
        worker = probe_tests.worker_functions()
        self.storage = Mock()
        self.commands = []
        worker["_r2"] = lambda: self.storage
        worker["_probe"] = lambda source: {"duration": 100.0, "width": 640, "height": 360, "has_audio": True}
        actions = iter(actions)

        def encode(command):
            self.commands.append(command)
            action = next(actions)
            if isinstance(action, Exception):
                raise action
            if action != "missing":
                Path(command[-1]).write_bytes(b"synthetic-output" if action == "valid" else b"")

        worker["_run"] = encode
        with patch.dict(os.environ, {"R2_BUCKET": "synthetic"}):
            return worker["_make_proxy"]("team/film.mp4")

    def test_absent_or_empty_proxy_cannot_reach_storage(self):
        for action in ("missing", "empty"):
            with self.subTest(action=action):
                with self.assertRaisesRegex(RuntimeError, "proxy"):
                    self.run_proxy([action, "valid"])
                self.storage.upload_file.assert_not_called()

    def test_failed_seek_thumbnail_retries_first_frame_before_publication(self):
        result = self.run_proxy(["valid", RuntimeError("seek passed video end"), "valid"])
        self.assertEqual(len(self.commands), 3)
        self.assertIn("-ss", self.commands[1])
        self.assertNotIn("-ss", self.commands[2])
        self.assertEqual(self.storage.upload_file.call_count, 2)
        self.assertGreater(result["proxy_bytes"], 0)

    def test_missing_or_empty_seek_thumbnail_retries_first_frame(self):
        for action in ("missing", "empty"):
            with self.subTest(action=action):
                result = self.run_proxy(["valid", action, "valid"])
                self.assertEqual(len(self.commands), 3)
                self.assertNotIn("-ss", self.commands[-1])
                self.assertEqual(self.storage.upload_file.call_count, 2)
                self.assertGreater(result["proxy_bytes"], 0)

    def test_unavailable_fallback_thumbnail_cannot_publish_partial_proxy(self):
        for action in ("missing", "empty"):
            with self.subTest(action=action):
                with self.assertRaisesRegex(RuntimeError, "thumbnail"):
                    self.run_proxy(["valid", action, action])
                self.storage.upload_file.assert_not_called()

    def test_existing_successful_thumbnail_does_not_add_work(self):
        result = self.run_proxy(["valid", "valid"])
        self.assertEqual(len(self.commands), 2)
        self.assertEqual(self.storage.upload_file.call_count, 2)
        self.assertEqual(result["duration_seconds"], 100.0)
        self.assertEqual(result["source_width"], 640)

    def test_proxy_encoding_failure_does_not_retry_or_publish(self):
        with self.assertRaisesRegex(RuntimeError, "encoding failed"):
            self.run_proxy([RuntimeError("encoding failed")])
        self.assertEqual(len(self.commands), 1)
        self.storage.upload_file.assert_not_called()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Synthetic video tools unavailable")
    def test_actual_longer_audio_film_recovers_a_decodable_thumbnail(self):
        import cv2

        with tempfile.TemporaryDirectory(prefix="aim-long-audio-proxy-") as directory:
            source = Path(directory) / "source.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "color=c=red:s=64x32:r=10:d=0.2", "-f", "lavfi", "-i",
                            "sine=duration=4:sample_rate=8000", "-c:v", "libx264", "-threads", "1",
                            "-c:a", "aac", str(source)], check=True, capture_output=True, timeout=15)
            worker = probe_tests.worker_functions()
            storage = Mock()
            storage.download_file.side_effect = lambda bucket, key, filename: shutil.copyfile(source, filename)
            saved = {}

            def save(filename, bucket, key, **kwargs):
                destination = Path(directory) / Path(key).name
                shutil.copyfile(filename, destination)
                saved[key] = destination

            storage.upload_file.side_effect = save
            worker["_r2"] = lambda: storage
            native_run = subprocess.run

            def bounded_run(*args, **kwargs):
                kwargs.setdefault("timeout", 15)
                return native_run(*args, **kwargs)

            with patch.dict(os.environ, {"R2_BUCKET": "synthetic"}), \
                    patch.object(subprocess, "run", side_effect=bounded_run):
                result = worker["_make_proxy"]("team/film.mp4")
            self.assertEqual(len(saved), 2)
            self.assertEqual(result["duration_seconds"], 4.0)
            self.assertTrue(worker["_probe"](saved[result["proxy_key"]])["has_audio"])
            thumbnail = cv2.imread(str(saved[result["thumbnail_key"]]))
            self.assertIsNotNone(thumbnail)
            self.assertEqual(thumbnail.shape[:2], (320, 640))
            self.assertGreater(thumbnail[:, :, 2].mean(), 200)


if __name__ == "__main__":
    unittest.main()
