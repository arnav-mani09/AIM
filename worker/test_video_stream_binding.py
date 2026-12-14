"""Synthetic multi-stream parity; no game footage or model inference."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from worker import test_film_probe as probe_tests


class VideoStreamBindingTest(unittest.TestCase):
    def setUp(self):
        self.prober = probe_tests.FilmProbeTest()
        self.prober.setUp()

    def test_proxy_maps_the_same_first_video_stream_as_probe(self):
        unused, storage, commands = self.prober.run_proxy(self.prober.metadata)
        command = commands[0]
        mappings = [command[index + 1] for index, value in enumerate(command) if value == "-map"]
        self.assertIn("0:v:0", mappings)
        self.assertIn("0:a:0?", mappings)
        self.assertEqual(storage.upload_file.call_count, 2)

    def test_silent_proxy_explicitly_maps_video_without_requesting_audio(self):
        self.prober.metadata["streams"].pop()
        unused, storage, commands = self.prober.run_proxy(self.prober.metadata)
        command = commands[0]
        mappings = [command[index + 1] for index, value in enumerate(command) if value == "-map"]
        self.assertEqual(mappings, ["0:v:0"])
        self.assertIn("-an", command)
        self.assertEqual(storage.upload_file.call_count, 2)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Synthetic video tools unavailable")
    def test_detector_and_event_reader_use_same_stream_despite_second_default(self):
        import cv2
        from worker import vision

        with tempfile.TemporaryDirectory(prefix="aim-synthetic-multistream-") as directory:
            source = Path(directory) / "two-streams.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "color=c=red:s=64x32:r=10:d=0.2", "-f", "lavfi", "-i",
                            "color=c=blue:s=32x64:r=10:d=0.2", "-f", "lavfi", "-i",
                            "sine=frequency=440:sample_rate=8000:duration=0.2", "-map", "0:v", "-map", "1:v",
                            "-map", "2:a", "-c:v", "libx264", "-threads", "1", "-c:a", "aac", "-disposition:v:0", "0",
                            "-disposition:v:1", "default", str(source)],
                           check=True, capture_output=True, timeout=15)
            info = probe_tests.worker_functions()["_probe"](source)
            capture = cv2.VideoCapture(str(source))
            try:
                success, native = capture.read()
                self.assertTrue(success)
            finally:
                capture.release()
            frames = list(vision.read_frames(source, 10, info["width"], info["height"]))
            self.assertEqual((info["height"], info["width"]), native.shape[:2])
            self.assertGreater(native[:, :, 2].mean(), native[:, :, 0].mean())
            self.assertEqual(len(frames), 2)
            self.assertTrue(all(image.shape == native.shape for unused, image in frames))
            for unused, image in frames:
                means = image.mean(axis=(0, 1))
                self.assertGreater(means[2], means[0])
            proxy = Path(directory) / "saved-proxy.mp4"
            storage = Mock()
            storage.download_file.side_effect = lambda bucket, key, destination: shutil.copyfile(source, destination)

            def save_proxy(filename, bucket, key, **kwargs):
                if key.endswith(".proxy-720p.mp4"):
                    shutil.copyfile(filename, proxy)

            storage.upload_file.side_effect = save_proxy
            worker = probe_tests.worker_functions()
            worker["_r2"] = lambda: storage
            worker["_run"] = lambda command: subprocess.run(command, check=True, capture_output=True, timeout=15)
            with patch.dict(os.environ, {"R2_BUCKET": "synthetic-bucket"}):
                worker["_make_proxy"]("teams/3/film/two-streams.mp4")
            proxy_info = worker["_probe"](proxy)
            self.assertTrue(proxy_info["has_audio"])
            capture = cv2.VideoCapture(str(proxy))
            try:
                success, playback = capture.read()
                self.assertTrue(success)
                self.assertEqual(playback.shape, native.shape)
                self.assertGreater(playback[:, :, 2].mean(), playback[:, :, 0].mean())
            finally:
                capture.release()


if __name__ == "__main__":
    unittest.main()
