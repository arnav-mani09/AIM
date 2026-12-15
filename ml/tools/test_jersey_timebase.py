"""Synthetic sampled-duration and empty-result contracts."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from . import jersey_model
except ImportError:
    import jersey_model


class JerseyTimebaseTest(unittest.TestCase):
    def setUp(self):
        self.doc = {"fps": 10, "tracks": {
            "7": {"start": 1, "end": 3, "frames": 20, "group": 0},
        }}
        self.numbers = {"7": {"number": "12", "confidence": 0.95}}

    def test_player_observation_seconds_use_document_sample_rate(self):
        for fps in (10, 20, 30, 50, 120):
            with self.subTest(fps=fps):
                self.doc["fps"] = fps
                result = jersey_model.join_players(self.doc, self.numbers, None)
                self.assertEqual(result["0#12"]["seconds"], round(20 / fps, 1))

    def test_legacy_document_without_rate_keeps_ten_fps_behavior(self):
        del self.doc["fps"]
        self.assertEqual(jersey_model.join_players(self.doc, self.numbers, None)["0#12"]["seconds"], 2.0)

    def test_invalid_sample_rate_cannot_publish_durations(self):
        for fps in (0, -1, True, None, "10", float("inf"), float("nan")):
            with self.subTest(fps=fps):
                self.doc["fps"] = fps
                with self.assertRaisesRegex(ValueError, "sample rate"):
                    jersey_model.join_players(self.doc, self.numbers, None)

    def run_cli(self, root):
        tracks = root / "synthetic.v4.json"
        tracks.write_text(json.dumps(self.doc))
        (root / "synthetic.v4.jerseys.json").write_text(json.dumps(self.numbers))
        with patch.object(jersey_model, "JER", root), patch.object(jersey_model, "TRACKS", root), \
                redirect_stdout(io.StringIO()):
            jersey_model.cmd_players(tracks, "", 0.5)

    def test_empty_track_document_can_publish_empty_player_artifact(self):
        self.doc["tracks"] = {}
        self.numbers = {}
        with tempfile.TemporaryDirectory(prefix="aim-jersey-empty-") as directory:
            root = Path(directory)
            self.run_cli(root)
            self.assertEqual(json.loads((root / "synthetic.v4.players.json").read_text()), {})

    def test_cli_persists_duration_from_document_rate(self):
        self.doc["fps"] = 20
        with tempfile.TemporaryDirectory(prefix="aim-jersey-rate-") as directory:
            root = Path(directory)
            self.run_cli(root)
            self.assertEqual(json.loads((root / "synthetic.v4.players.json").read_text())["0#12"]["seconds"], 1.0)

    def test_invalid_rate_preserves_existing_cli_output(self):
        self.doc["fps"] = 0
        with tempfile.TemporaryDirectory(prefix="aim-jersey-rate-") as directory:
            root = Path(directory)
            output = root / "synthetic.v4.players.json"
            output.write_bytes(b"existing synthetic output")
            with self.assertRaisesRegex(ValueError, "sample rate"):
                self.run_cli(root)
            self.assertEqual(output.read_bytes(), b"existing synthetic output")


if __name__ == "__main__":
    unittest.main()
