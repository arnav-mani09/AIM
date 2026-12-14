"""Synthetic odd-raster proxy tests without film, inference, or cloud access."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from worker import test_film_probe as probe_tests


class ProxyDimensionsTest(unittest.TestCase):
    def command(self, width, height):
        prober = probe_tests.FilmProbeTest()
        prober.setUp()
        prober.metadata["streams"][0].update(width=width, height=height)
        unused, unused_storage, commands = prober.run_proxy(prober.metadata)
        return commands[0]

    def test_small_odd_rasters_are_padded_without_cropping_or_scaling(self):
        for width, height in ((65, 33), (64, 33), (65, 32), (1, 1)):
            with self.subTest(width=width, height=height):
                command = self.command(width, height)
                self.assertIn("-vf", command)
                self.assertEqual(command[command.index("-vf") + 1], "pad=ceil(iw/2)*2:ceil(ih/2)*2")

    def test_small_even_rasters_keep_existing_no_scale_path(self):
        self.assertNotIn("-vf", self.command(64, 32))

    def test_tall_odd_rasters_keep_existing_even_scale_path(self):
        command = self.command(1001, 1003)
        self.assertEqual(command[command.index("-vf") + 1], "scale=-2:720")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Synthetic video tools unavailable")
    def test_actual_odd_mov_encodes_proxy_and_thumbnail_without_altering_source_geometry(self):
        import cv2

        for width, height in ((65, 33), (64, 33), (65, 32)):
            with self.subTest(width=width, height=height), tempfile.TemporaryDirectory(prefix="aim-odd-proxy-") as directory:
                source = Path(directory) / "source.mov"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                                f"testsrc=size={width}x{height}:rate=10:duration=0.2",
                                "-c:v", "png", str(source)], check=True, capture_output=True, timeout=15)
                worker = probe_tests.worker_functions()
                storage = Mock()
                storage.download_file.side_effect = lambda bucket, key, destination: shutil.copyfile(source, destination)
                saved = {}

                def save_artifact(filename, bucket, key, **kwargs):
                    destination = Path(directory) / Path(key).name
                    shutil.copyfile(filename, destination)
                    saved[key] = destination

                storage.upload_file.side_effect = save_artifact
                worker["_r2"] = lambda: storage
                worker["_run"] = lambda command: subprocess.run(command, check=True, capture_output=True, timeout=15)
                with patch.dict(os.environ, {"R2_BUCKET": "synthetic-bucket"}):
                    result = worker["_make_proxy"]("teams/3/film/odd.mov")
                self.assertEqual((result["source_width"], result["source_height"]), (width, height))
                self.assertEqual(len(saved), 2)
                self.assertGreater(saved[result["thumbnail_key"]].stat().st_size, 0)
                capture = cv2.VideoCapture(str(saved[result["proxy_key"]]))
                try:
                    success, image = capture.read()
                    self.assertTrue(success)
                    self.assertEqual(image.shape[:2], (height + height % 2, width + width % 2))
                finally:
                    capture.release()
                self.assertEqual(worker["_probe"](source)["width"], width)
                self.assertEqual(worker["_probe"](source)["height"], height)


if __name__ == "__main__":
    unittest.main()
