"""Synthetic player grouping contracts; no film, inference, or file writes."""

import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from . import jersey_model
except ImportError:
    import jersey_model


class JerseyGroupIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.doc = {"fps": 10, "tracks": {
            "7": {"start": 1, "end": 3, "frames": 20, "group": 0},
            "8": {"start": 4, "end": 6, "frames": 20, "group": 0},
        }}
        self.numbers = {"7": {"number": "12", "confidence": 0.95}}
        self.stitch_map = {"7": "7", "8": "7"}

    def test_conflicting_known_teams_cannot_share_a_stitched_identity(self):
        self.doc["tracks"]["8"]["group"] = 1
        for tracks in (self.doc["tracks"], dict(reversed(list(self.doc["tracks"].items())))):
            with self.subTest(order=list(tracks)):
                with self.assertRaisesRegex(ValueError, "Stitched.*team"):
                    jersey_model.join_players(dict(self.doc, tracks=tracks), self.numbers, self.stitch_map)

    def test_same_team_stitched_tracks_keep_their_identity(self):
        result = jersey_model.join_players(self.doc, self.numbers, self.stitch_map)
        self.assertEqual(result, {"0#12": {"team": 0, "number": "12", "tracks": ["7", "8"], "seconds": 4.0}})

    def test_unsure_track_can_keep_existing_single_known_team_inheritance(self):
        self.doc["tracks"]["8"]["group"] = "unsure"
        result = jersey_model.join_players(self.doc, self.numbers, self.stitch_map)
        self.assertEqual(result["0#12"]["tracks"], ["7", "8"])

    def test_separate_teams_can_keep_the_same_number(self):
        self.doc["tracks"]["8"]["group"] = 1
        self.numbers["8"] = {"number": "12", "confidence": 0.95}
        result = jersey_model.join_players(self.doc, self.numbers, None)
        self.assertEqual({key: value["tracks"] for key, value in result.items()}, {"0#12": ["7"], "1#12": ["8"]})

    def test_failure_does_not_mutate_input_evidence(self):
        self.doc["tracks"]["8"]["group"] = 1
        before = copy.deepcopy((self.doc, self.numbers, self.stitch_map))
        with self.assertRaises(ValueError):
            jersey_model.join_players(self.doc, self.numbers, self.stitch_map)
        self.assertEqual((self.doc, self.numbers, self.stitch_map), before)

    def test_empty_tracks_remain_empty(self):
        self.assertEqual(jersey_model.join_players({"fps": 10, "tracks": {}}, {}, None), {})

    def test_cli_keeps_existing_player_artifact_when_grouping_is_rejected(self):
        self.doc["tracks"]["8"]["group"] = 1
        with tempfile.TemporaryDirectory(prefix="aim-jersey-group-") as directory:
            root = Path(directory)
            tracks = root / "synthetic.v4.json"
            tracks.write_text(json.dumps(self.doc))
            (root / "synthetic.v4.jerseys.json").write_text(json.dumps(self.numbers))
            (root / "synthetic.v4.stitch_map.json").write_text(json.dumps(self.stitch_map))
            output = root / "synthetic.v4.players.json"
            output.write_bytes(b"existing synthetic artifact")
            with patch.object(jersey_model, "JER", root), patch.object(jersey_model, "TRACKS", root):
                with self.assertRaisesRegex(ValueError, "Stitched.*team"):
                    jersey_model.cmd_players(tracks, "", 0.5)
            self.assertEqual(output.read_bytes(), b"existing synthetic artifact")


if __name__ == "__main__":
    unittest.main()
