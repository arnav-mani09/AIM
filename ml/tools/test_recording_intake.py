import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from recording_intake import prepare, sample_times, source_fingerprint


class RecordingIntakeTest(unittest.TestCase):
    def test_samples_are_ordered_unique_and_inside_source(self):
        for duration in (0.001, 1, 2817.483333):
            times = sample_times(duration, 24)
            self.assertEqual(times, sorted(set(times)))
            self.assertTrue(all(0 <= second < duration for second in times))

    def test_bad_duration_and_sample_counts_fail(self):
        for duration in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                sample_times(duration, 24)
        for count in (True, 1, 101, 2.5):
            with self.assertRaises(ValueError):
                sample_times(10, count)

    def test_source_is_unchanged_and_existing_output_is_protected(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.mov"
            source.write_bytes(b"synthetic video sentinel")
            output = Path(directory) / "samples"
            original = source_fingerprint(source)
            probe = {"format": {"duration": "10"}, "streams": [{"codec_type": "video"}]}

            def extract(command, **kwargs):
                self.assertIn("-an", command)
                self.assertIn("-n", command)
                Path(command[-1]).write_bytes(b"synthetic frame")

            with patch("recording_intake.subprocess.check_output", return_value=json.dumps(probe)), patch("recording_intake.subprocess.run", side_effect=extract):
                manifest_path = prepare(source, output, count=2, permission="User reports permission")
                manifest = json.loads(manifest_path.read_text())
                self.assertEqual(manifest["status"], "sampled_not_coverage_verified")
                self.assertFalse(manifest["coverage_verified"])
                self.assertFalse(manifest["constant_speed_verified"])
                self.assertEqual(manifest["permission"]["status"], "user_attested")
                with self.assertRaises(FileExistsError):
                    prepare(source, output, count=2)
            self.assertEqual(source_fingerprint(source), original)

    def test_missing_sample_marks_intake_incomplete(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.mov"
            source.write_bytes(b"sentinel")
            output = Path(directory) / "samples"
            probe = {"format": {"duration": "10"}, "streams": [{"codec_type": "video"}]}
            with patch("recording_intake.subprocess.check_output", return_value=json.dumps(probe)), patch("recording_intake.subprocess.run"):
                with self.assertRaisesRegex(ValueError, "No sample frame"):
                    prepare(source, output, count=2)
            self.assertEqual(json.loads((output / "intake.json").read_text())["status"], "incomplete_do_not_use")


if __name__ == "__main__":
    unittest.main()
