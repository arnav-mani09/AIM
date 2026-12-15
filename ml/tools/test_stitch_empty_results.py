"""Zero-observation and no-review-selection contracts for offline stitching."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2

try:
    from . import stitch_tracks
except ImportError:
    import stitch_tracks


class StitchEmptyResultsTest(unittest.TestCase):
    def test_empty_summary_has_unavailable_median_and_share(self):
        self.assertEqual(stitch_tracks.summary({}, 10), {
            "tracks": 0, "median_s": None, "share_time_in_tracks_over_10s": None,
        })

    def test_populated_summary_preserves_existing_values(self):
        tracks = {"1": {"start": 0, "end": 12, "frames": 100},
                  "2": {"start": 20, "end": 24, "frames": 25}}
        self.assertEqual(stitch_tracks.summary(tracks, 10), {
            "tracks": 2, "median_s": 8.0, "share_time_in_tracks_over_10s": 0.8,
        })

    def test_empty_cli_can_publish_empty_map_and_tracks(self):
        with tempfile.TemporaryDirectory(prefix="aim-stitch-empty-") as directory:
            source = Path(directory) / "synthetic.json"
            document = {"fps": 10, "frames": [[0.0, []]], "tracks": {}}
            source.write_text(json.dumps(document))
            with patch("sys.argv", ["stitch_tracks.py", str(source)]), redirect_stdout(io.StringIO()):
                stitch_tracks.main()
            rebuilt = json.loads((source.parent / "synthetic.stitched.json").read_text())
            self.assertEqual(rebuilt["tracks"], {})
            self.assertEqual(rebuilt["frames"], [[0.0, []]])
            self.assertEqual(json.loads((source.parent / "synthetic.stitch_map.json").read_text()),
                             {"map": {}, "links": []})
            self.assertEqual(json.loads(source.read_text()), document)

    def test_no_links_skip_review_video_and_image_writes(self):
        with patch.object(cv2, "VideoCapture", side_effect=AssertionError("Video forbidden")) as capture, \
                patch.object(cv2, "imwrite", side_effect=AssertionError("Images forbidden")) as write:
            self.assertEqual(stitch_tracks.check_sheets(Path("never-open.mp4"), {}, [], 16,
                                                       Path("never-write.json")), [])
            capture.assert_not_called()
            write.assert_not_called()

    def test_nonpositive_review_count_skips_video_even_with_links(self):
        for count in (0, -1):
            with self.subTest(count=count), \
                    patch.object(cv2, "VideoCapture", side_effect=AssertionError("Video forbidden")) as capture:
                self.assertEqual(stitch_tracks.check_sheets(Path("never-open.mp4"), {}, [{"from": 1}], count,
                                                           Path("never-write.json")), [])
                capture.assert_not_called()


if __name__ == "__main__":
    unittest.main()
