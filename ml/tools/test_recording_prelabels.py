import copy
import unittest

from recording_prelabels import validate_rectangles, validate_task_binding
from recording_tasks import frame_task


class DraftRectangleTest(unittest.TestCase):
    def test_task_image_and_recording_context_cannot_be_substituted(self):
        record = {"filename": "frame.jpg", "sha256": "frame-hash", "recording_second": 5}
        task = frame_task("game", "frame.jpg", 5, "source-hash", "frame-hash")
        validate_task_binding(task, record, "game", "source-hash")
        for key, value in (("image", "another-image.jpg"), ("source_recording_second", 50), ("source_sha256", "other-source"), ("game_id", "another-game")):
            changed = copy.deepcopy(task)
            changed["data"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_task_binding(changed, record, "game", "source-hash")

    def rectangle(self):
        return {"score": 0.8, "value": {"x": 10, "y": 20, "width": 30, "height": 40, "rectanglelabels": ["ball"]}}

    def test_valid_and_zero_detection_results_are_accepted(self):
        validate_rectangles([])
        for name in ("ball", "player", "referee", "rim"):
            rectangle = self.rectangle()
            rectangle["value"]["rectanglelabels"] = [name]
            validate_rectangles([rectangle])

    def test_invalid_drafts_cannot_be_published(self):
        for field, value in (("x", -1), ("width", 0), ("width", 100), ("height", float("nan")), ("y", True), ("rectanglelabels", ["coach"])):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                rectangle = copy.deepcopy(self.rectangle())
                rectangle["value"][field] = value
                validate_rectangles([rectangle])
        for score in (float("inf"), -1, 1.1, True):
            with self.subTest(score=score), self.assertRaises(ValueError):
                rectangle = self.rectangle()
                rectangle["score"] = score
                validate_rectangles([rectangle])


if __name__ == "__main__":
    unittest.main()
