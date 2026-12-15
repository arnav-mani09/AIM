"""Synthetic report publication and small review-selection regressions."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import pickle
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

try:
    from . import jersey_numbers
except ImportError:
    import jersey_numbers


class JerseyReportIntegrityTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="aim-jersey-report-")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.source = self.root / "synthetic.json"
        self.output = self.root / "synthetic.jerseys.json"
        self.doc = {"tracks": {"7": {"frames": 40, "group": 0}}, "group_centers_lab": [[80, 128, 128], [180, 128, 128]]}
        self.reads = [["7", 0.4, [["12", 0.95]]], ["7", 0.8, [["12", 0.95]]]]
        changed = patch.object(jersey_numbers, "OUT", self.root)
        changed.start()
        self.addCleanup(changed.stop)

    def report(self, count=0):
        self.source.write_text(json.dumps(self.doc))
        (self.root / "synthetic.reads.json").write_text(json.dumps(self.reads))
        output = io.StringIO()
        with redirect_stdout(output):
            jersey_numbers.report(self.source, count)
        return output.getvalue()

    def test_empty_report_does_not_require_two_color_centers(self):
        self.doc = {"tracks": {}}
        self.reads = []
        self.report(count=16)
        self.assertEqual(json.loads(self.output.read_text()), {})

    def test_unassigned_report_does_not_invent_team_names(self):
        self.doc.pop("group_centers_lab")
        self.reads = [["7", 0.4, []]]
        self.report()
        self.assertIsNone(json.loads(self.output.read_text())["7"]["number"])

    def test_known_number_with_unsure_team_needs_no_invented_color_centers(self):
        self.doc["tracks"]["7"]["group"] = "unsure"
        self.doc["group_centers_lab"] = []
        self.report()
        self.assertEqual(json.loads(self.output.read_text())["7"]["number"], "12")

    def test_unknown_track_cannot_replace_existing_number_evidence(self):
        self.output.write_bytes(b"existing synthetic evidence")
        self.reads = [["8", 0.4, [["12", 0.95]]], ["8", 0.8, [["12", 0.95]]]]
        with self.assertRaisesRegex(ValueError, "track"):
            self.report()
        self.assertEqual(self.output.read_bytes(), b"existing synthetic evidence")

    def test_invalid_team_context_does_not_replace_existing_evidence(self):
        self.output.write_bytes(b"existing synthetic evidence")
        self.doc["group_centers_lab"] = []
        with self.assertRaises((ValueError, IndexError)):
            self.report()
        self.assertEqual(self.output.read_bytes(), b"existing synthetic evidence")

    def test_valid_number_report_keeps_existing_vote_contract(self):
        self.report()
        result = json.loads(self.output.read_text())["7"]
        self.assertEqual(result["number"], "12")
        self.assertEqual(result["agree"], 2)
        self.assertEqual(result["confidence"], 0.5)

    def test_empty_sheet_selection_needs_no_crops_or_image_writes(self):
        for count in (0, 16):
            with self.subTest(count=count), patch.object(cv2, "imwrite") as write:
                self.assertEqual(jersey_numbers.sheet(self.root / "missing.pkl", {}, count,
                                                     self.root / "synthetic.check.jpg"), [])
                write.assert_not_called()

    def test_one_available_track_caps_selection_and_writes_one_nonempty_sheet(self):
        ok, encoded = cv2.imencode(".jpg", np.full((20, 20, 3), [0, 0, 255], dtype=np.uint8))
        self.assertTrue(ok)
        crops = self.root / "synthetic.crops.pkl"
        crops.write_bytes(pickle.dumps([("7", 0.4, encoded.tobytes())]))
        with patch.object(cv2, "imwrite", return_value=True) as write:
            picked = jersey_numbers.sheet(crops, {"7": {"number": "12"}}, 16,
                                          self.root / "synthetic.check.jpg")
        self.assertEqual(picked, ["7"])
        write.assert_called_once()
        self.assertGreater(write.call_args.args[1].size, 0)

    def test_report_minutes_use_declared_sample_rate(self):
        self.doc["fps"] = 20
        self.doc["tracks"]["7"]["frames"] = 1200
        self.assertIn("screen time covered: 1 of 1 player-minutes", self.report())

    def test_crop_gate_keeps_three_seconds_at_each_sample_rate(self):
        for fps in (5, 10, 20, 50):
            for count, included in ((3 * fps - 1, False), (3 * fps, True)):
                with self.subTest(fps=fps, count=count):
                    doc = {"fps": fps, "tracks": {"7": {"frames": count}},
                           "frames": [[index / fps, [[1, 0, 0, 100, 200, 0.95, 7]]]
                                      for index in range(count)]}
                    self.assertEqual("7" in jersey_numbers.pick_crops(doc), included)

    def test_invalid_track_rate_cannot_overwrite_report_or_select_crops(self):
        self.output.write_bytes(b"existing synthetic evidence")
        for fps in (0, True, None, "10", float("nan"), float("inf")):
            with self.subTest(fps=fps):
                self.doc["fps"] = fps
                with self.assertRaisesRegex(ValueError, "sample rate"):
                    self.report()
                with self.assertRaisesRegex(ValueError, "sample rate"):
                    jersey_numbers.pick_crops({"fps": fps, "tracks": {}, "frames": []})
                self.assertEqual(self.output.read_bytes(), b"existing synthetic evidence")


if __name__ == "__main__":
    unittest.main()
