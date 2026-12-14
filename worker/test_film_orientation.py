"""Orientation contracts using fake metadata and an optional generated clip."""

import copy
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from worker import test_film_probe as probe_tests


class FilmOrientationTest(unittest.TestCase):
    def setUp(self):
        self.prober = probe_tests.FilmProbeTest()
        self.prober.setUp()

    def probe(self, rotations=None, tag=None):
        metadata = copy.deepcopy(self.prober.metadata)
        video = metadata["streams"][0]
        if rotations is not None:
            video["side_data_list"] = [{"rotation": rotation} for rotation in rotations]
        if tag is not None:
            video["tags"] = {"rotate": tag}
        return self.prober.probe(metadata)[0]

    def test_quarter_turns_report_decoded_not_coded_dimensions(self):
        for rotation in (90, -90, 270, -270, 450, "90"):
            with self.subTest(rotation=rotation):
                info = self.probe([rotation])
                self.assertEqual((info["width"], info["height"]), (1080, 1920))

    def test_identity_and_half_turns_preserve_dimensions(self):
        for rotation in (0, 180, -180, 360, -360):
            with self.subTest(rotation=rotation):
                info = self.probe([rotation])
                self.assertEqual((info["width"], info["height"]), (1920, 1080))

    def test_legacy_rotation_tag_is_supported(self):
        info = self.probe(tag="270")
        self.assertEqual((info["width"], info["height"]), (1080, 1920))

    def test_equivalent_matrix_and_tag_do_not_double_rotate(self):
        info = self.probe([90], tag="-270")
        self.assertEqual((info["width"], info["height"]), (1080, 1920))

    def test_conflicting_orientation_evidence_is_rejected(self):
        for rotations, tag in (([90], "180"), ([90, 270], None)):
            with self.subTest(rotations=rotations, tag=tag), self.assertRaises(ValueError):
                self.probe(rotations, tag)

    def test_invalid_or_unsupported_rotations_fail_closed(self):
        for rotation in (True, False, None, "nan", "inf", "1e309", "unavailable", 45, 89.5):
            with self.subTest(rotation=rotation), self.assertRaises(ValueError):
                self.probe([rotation])

    def test_probe_requests_rotation_evidence_explicitly(self):
        unused, call = self.prober.probe(self.prober.metadata)
        entries = call.args[0][call.args[0].index("-show_entries") + 1]
        self.assertIn("stream_side_data=rotation", entries)
        self.assertIn("stream_tags=rotate", entries)

    def test_malformed_orientation_containers_are_rejected(self):
        for field, value in (("side_data_list", None), ("side_data_list", {}),
                             ("side_data_list", [None]), ("tags", None), ("tags", [])):
            with self.subTest(field=field, value=value):
                metadata = copy.deepcopy(self.prober.metadata)
                metadata["streams"][0][field] = value
                with self.assertRaises(ValueError):
                    self.prober.probe(metadata)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Synthetic video tools unavailable")
    def test_generated_rotation_matches_actual_decoder_geometry(self):
        help_text = subprocess.run(["ffmpeg", "-hide_banner", "-h", "full"],
                                   check=True, capture_output=True, text=True, timeout=15).stdout
        if "-display_rotation" not in help_text:
            self.skipTest("Installed ffmpeg cannot create explicit display-rotation fixtures")
        import cv2
        from worker import vision

        with tempfile.TemporaryDirectory(prefix="aim-synthetic-orientation-") as directory:
            base = Path(directory) / "base.mp4"
            rotated = Path(directory) / "rotated.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            "color=c=black:s=64x32:r=10:d=0.2,drawbox=x=4:y=4:w=16:h=8:color=white:t=fill",
                            "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p", str(base)],
                           check=True, capture_output=True, timeout=15)
            for rotation in (0, 90, -90, 180, 270):
                with self.subTest(rotation=rotation):
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-display_rotation:v:0", str(rotation),
                                    "-i", str(base), "-c", "copy", str(rotated)],
                                   check=True, capture_output=True, timeout=15)
                    info = probe_tests.worker_functions()["_probe"](rotated)
                    capture = cv2.VideoCapture(str(rotated))
                    try:
                        success, native = capture.read()
                        self.assertTrue(success)
                    finally:
                        capture.release()
                    self.assertEqual((info["height"], info["width"]), native.shape[:2])
                    frames = list(vision.read_frames(rotated, 10, info["width"], info["height"]))
                    self.assertEqual(len(frames), 2)
                    self.assertTrue(all(image.shape == native.shape for unused, image in frames))


if __name__ == "__main__":
    unittest.main()
