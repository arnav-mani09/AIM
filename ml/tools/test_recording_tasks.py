import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from recording_intake import source_fingerprint
from recording_tasks import frame_task, prepare_tasks, validate_selection


class RecordingTasksTest(unittest.TestCase):
    def test_selection_rejects_invalid_times_and_traversal(self):
        for game_id, seconds in (("../test", [1]), ("game", []), ("game", [1, 1.0]), ("game", [True]), ("game", [10]), ("game", [float("nan")]), ("game", [-1])):
            with self.subTest(game_id=game_id, seconds=seconds), self.assertRaises(ValueError):
                validate_selection(game_id, seconds, 10)
        self.assertEqual(validate_selection("game-one", [2.5, 0], 10), [0, 2.5])

    def test_tasks_have_no_annotations_predictions_or_invented_game_clock(self):
        task = frame_task("game-one", "frame.jpg", 2.5, "source-hash", "frame-hash")
        self.assertEqual(set(task), {"data"})
        self.assertEqual(task["data"]["source_recording_second"], 2.5)
        self.assertEqual(task["data"]["split"], "train")
        self.assertNotIn("game_clock", task["data"])

    def fixture(self, directory):
        source = directory / "source.mov"
        source.write_bytes(b"synthetic-source")
        intake = directory / "intake.json"
        intake.write_text(json.dumps({"source_path": str(source), "source_sha256": source_fingerprint(source), "probe": {"format": {"duration": "10"}}, "role": "training_development", "permission": {"status": "user_attested"}}))
        return source, intake

    def test_frames_and_tasks_are_hash_bound_without_source_changes(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, intake = self.fixture(root)
            original = source_fingerprint(source)

            def extract(command, **kwargs):
                self.assertIn("-an", command)
                self.assertNotIn("-vf", command)
                Image.new("RGB", (32, 24), "red").save(command[-1])

            with patch("recording_tasks.subprocess.run", side_effect=extract):
                path = prepare_tasks(intake, "game-one", [1, 2], root / "frames", root / "tasks")
                with self.assertRaises(FileExistsError):
                    prepare_tasks(intake, "game-one", [1], root / "frames", root / "tasks")
            tasks = json.loads(path.read_text())
            manifest = json.loads((path.parent / "manifest.json").read_text())
            self.assertEqual(len(tasks), 2)
            self.assertEqual(manifest["status"], "ready_for_annotation_not_training")
            self.assertFalse(manifest["human_completeness_review"])
            self.assertEqual(manifest["tasks_sha256"], source_fingerprint(path))
            self.assertEqual(source_fingerprint(source), original)
            for task, frame in zip(tasks, manifest["frames"]):
                self.assertEqual(task["data"]["frame_sha256"], frame["sha256"])

    def test_stale_source_fails_before_creating_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source, intake = self.fixture(root)
            source.write_bytes(b"changed-source")
            with self.assertRaisesRegex(ValueError, "Source hash differs"):
                prepare_tasks(intake, "game-one", [1], root / "frames", root / "tasks")
            self.assertFalse((root / "tasks").exists())

    def test_failed_extraction_cannot_publish_tasks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _, intake = self.fixture(root)
            with patch("recording_tasks.subprocess.run", side_effect=RuntimeError("synthetic failure")), self.assertRaises(RuntimeError):
                prepare_tasks(intake, "game-one", [1], root / "frames", root / "tasks")
            self.assertFalse((root / "tasks" / "tasks.json").exists())
            self.assertEqual(json.loads((root / "tasks" / "manifest.json").read_text())["status"], "incomplete_do_not_import")


if __name__ == "__main__":
    unittest.main()
