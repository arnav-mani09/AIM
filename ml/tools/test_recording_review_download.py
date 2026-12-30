import json
import unittest
import zipfile

from PIL import Image

import test_recording_review_packet as packet_tests
from recording_review import digest
from recording_review_download import build_download


class RecordingReviewDownloadTest(unittest.TestCase):
    def setUp(self):
        self.fixture = packet_tests.RecordingReviewPacketTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.build()
        self.packet = self.fixture.output
        self.output = self.fixture.fixture.root / "download"

    def test_archive_opens_without_html_and_preserves_original_bytes(self):
        archive = build_download(self.packet, self.output)
        with zipfile.ZipFile(archive) as bundle:
            self.assertIsNone(bundle.testzip())
            names = bundle.namelist()
            self.assertFalse(any(name.endswith(".html") for name in names))
            prefix = "AIM-Calvin-Trine-Frame-Review/"
            self.assertEqual(bundle.read(prefix + "01-originals/frame-000-original.jpg"), self.fixture.original)
            self.assertIn(prefix + "03-start-here/question-01.png", names)
            guide = bundle.read(prefix + "START-HERE.txt").decode()
            self.assertIn("does NOT complete training approval", guide)
            binding = json.loads(bundle.read(prefix + "source-binding.json"))
            self.assertFalse(binding["human_completeness_review"])
            for name, expected in binding["files"].items():
                self.assertEqual(digest(bundle.read(prefix + name)), expected)
        with Image.open(self.output / prefix / "02-boxes/frame-000-draft.jpg") as image:
            self.assertEqual(image.size, (100, 50))

    def test_question_sheet_keeps_crop_pixels_at_native_size(self):
        build_download(self.packet, self.output)
        folder = self.output / "AIM-Calvin-Trine-Frame-Review"
        with Image.open(self.packet / "question-01.png") as marked:
            expected = marked.convert("RGB")
        review = json.loads((self.packet / "review-template.json").read_bytes())
        import textwrap

        lines = textwrap.wrap(review["questions"][0]["reason"], width=(480 * 2 - 60) // 11)
        header = 110 + len(lines) * 27
        with Image.open(folder / "03-start-here/question-01.png") as sheet:
            actual = sheet.crop((520, header, 520 + expected.width, header + expected.height))
            self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_guide_uses_actual_frame_and_question_counts(self):
        archive = build_download(self.packet, self.output)
        with zipfile.ZipFile(archive) as bundle:
            guide = bundle.read("AIM-Calvin-Trine-Frame-Review/START-HERE.txt").decode()
        self.assertIn("Frames: 1. Unresolved boxes: 1.", guide)
        self.assertNotIn("five numbered", guide)
        self.assertNotIn("all 16 frames", guide)

    def test_guide_without_questions_does_not_request_missing_folder(self):
        template = json.loads((self.packet / "review-template.json").read_bytes())
        template["questions"] = []
        raw = json.dumps(template).encode()
        (self.packet / "review-template.json").write_bytes(raw)
        inventory = json.loads((self.packet / "inventory.json").read_bytes())
        inventory["files"]["review-template.json"] = digest(raw)
        (self.packet / "inventory.json").write_text(json.dumps(inventory))
        archive = build_download(self.packet, self.output)
        with zipfile.ZipFile(archive) as bundle:
            guide = bundle.read("AIM-Calvin-Trine-Frame-Review/START-HERE.txt").decode()
            self.assertFalse(any("/03-start-here/" in name for name in bundle.namelist()))
        self.assertIn("Frames: 1. Unresolved boxes: 0.", guide)
        self.assertNotIn("03-start-here", guide)
        self.assertIn("No unresolved question crops", guide)

    def test_stale_asset_is_rejected_before_output_creation(self):
        (self.packet / "question-01.png").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "hash changed"):
            build_download(self.packet, self.output)
        self.assertFalse(self.output.exists())

    def test_never_replaces_a_previous_download(self):
        archive = build_download(self.packet, self.output)
        before = archive.read_bytes()
        with self.assertRaises(FileExistsError):
            build_download(self.packet, self.output)
        self.assertEqual(archive.read_bytes(), before)

    def test_unsafe_packet_filename_is_rejected(self):
        inventory = json.loads((self.packet / "inventory.json").read_bytes())
        inventory["files"]["../escape.png"] = "not-a-hash"
        (self.packet / "inventory.json").write_text(json.dumps(inventory))
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            build_download(self.packet, self.output)
        self.assertFalse(self.output.exists())

    def test_false_approval_cannot_be_added_by_repackaging(self):
        template = json.loads((self.packet / "review-template.json").read_bytes())
        template["human_completeness_review"] = True
        raw = json.dumps(template).encode()
        (self.packet / "review-template.json").write_bytes(raw)
        inventory = json.loads((self.packet / "inventory.json").read_bytes())
        inventory["files"]["review-template.json"] = digest(raw)
        (self.packet / "inventory.json").write_text(json.dumps(inventory))
        with self.assertRaisesRegex(ValueError, "unapproved"):
            build_download(self.packet, self.output)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
