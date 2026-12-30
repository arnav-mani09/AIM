import copy
import io
import json
import unittest
from unittest.mock import patch

from PIL import Image

from recording_review import digest
from recording_review_packet import build_packet, main
from recording_tasks import frame_task
import test_recording_review as review_tests


class RecordingReviewPacketTest(unittest.TestCase):
    def setUp(self):
        self.fixture = review_tests.RecordingReviewTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        fixture = self.fixture
        image = io.BytesIO()
        Image.new("RGB", (100, 50), "gray").save(image, format="JPEG")
        self.original = image.getvalue()
        (fixture.frames / "game" / "frame.jpg").write_bytes(self.original)
        fixture.record["sha256"] = digest(self.original)
        fixture.task = frame_task("game", "frame.jpg", 1, "source", fixture.record["sha256"])
        fixture.write(fixture.package / "tasks.json", [fixture.task])
        fixture.manifest["tasks_sha256"] = digest((fixture.package / "tasks.json").read_bytes())
        fixture.write(fixture.package / "manifest.json", fixture.manifest)
        fixture.predicted[0]["data"] = copy.deepcopy(fixture.task["data"])
        fixture.publish_drafts()
        fixture.decisions["predictions_sha256"] = fixture.run["predictions_sha256"]
        fixture.decision["decision"] = "uncertain"
        fixture.decision["reason"] = '<script>alert("untrusted note")</script>'
        fixture.write(fixture.path, fixture.decisions)
        self.output = fixture.root / "packet"

    def build(self):
        fixture = self.fixture
        return build_packet(fixture.package, fixture.drafts, fixture.path, fixture.frames, self.output)

    def test_bound_originals_and_native_crops_with_no_approval(self):
        result = self.build()
        self.assertEqual(len(result["frames"]), 1)
        self.assertEqual(len(result["questions"]), 1)
        self.assertFalse(result["human_completeness_review"])
        self.assertFalse(result["all_classes_reviewed"])
        self.assertIsNone(result["questions"][0]["reviewer_decision"])
        self.assertEqual(result["frames"][0]["completeness_review"], "not_reviewed")
        self.assertEqual((self.output / "frame-000-original.jpg").read_bytes(), self.original)
        question = result["questions"][0]
        left, top, right, bottom = question["crop_bounds_pixels"]
        with Image.open(self.output / question["crop"]) as crop:
            self.assertEqual(crop.size, (right - left, bottom - top))
        tasks = json.loads((self.output / "editable-drafts.json").read_bytes())
        self.assertFalse(tasks[0].get("annotations"))
        self.assertTrue(tasks[0]["predictions"])
        inventory = json.loads((self.output / "inventory.json").read_bytes())
        for name, expected in inventory["files"].items():
            self.assertEqual(digest((self.output / name).read_bytes()), expected)

    def test_html_escapes_review_notes_and_warns_about_completeness(self):
        self.build()
        page = (self.output / "index.html").read_text()
        self.assertNotIn('<script>', page)
        self.assertIn('&lt;script&gt;', page)
        self.assertIn('does not complete training-label approval', page)
        self.assertIn('Check every frame for missed objects', page)
        self.assertNotIn('https://', page)

    def test_source_mutation_is_rejected_without_output(self):
        (self.fixture.frames / "game" / "frame.jpg").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.build()
        self.assertFalse(self.output.exists())

    def test_decoded_size_mismatch_is_rejected_without_output(self):
        with patch("recording_review_packet.Image.open") as opening:
            opening.return_value.__enter__.return_value.size = (200, 50)
            with self.assertRaisesRegex(ValueError, "dimensions"):
                self.build()
        self.assertFalse(self.output.exists())

    def test_rebuild_never_overwrites_existing_packet(self):
        self.build()
        before = (self.output / "inventory.json").read_bytes()
        with self.assertRaises(FileExistsError):
            self.build()
        self.assertEqual((self.output / "inventory.json").read_bytes(), before)

    def test_retained_boxes_still_require_complete_review(self):
        self.fixture.decision["decision"] = "retain"
        self.fixture.write(self.fixture.path, self.fixture.decisions)
        result = self.build()
        self.assertEqual(result["questions"], [])
        self.assertFalse(result["human_completeness_review"])
        self.assertEqual(result["frames"][0]["draft_boxes"], 1)

    def test_cli_uses_same_verification_path(self):
        fixture = self.fixture
        arguments = ["packet", "--package", str(fixture.package), "--drafts", str(fixture.drafts),
                     "--decisions", str(fixture.path), "--frames-root", str(fixture.frames), "--output", str(self.output)]
        with patch("sys.argv", arguments), patch("builtins.print") as output:
            main()
        self.assertEqual(json.loads(output.call_args.args[0])["questions"], 1)


if __name__ == "__main__":
    unittest.main()
