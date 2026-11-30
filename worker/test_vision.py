import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from worker import vision


class FrameDecodeTest(unittest.TestCase):
    def process(self, chunks, returncode=0):
        stream = Mock()
        stream.read.side_effect = chunks
        return SimpleNamespace(stdout=stream, wait=Mock(return_value=returncode),
                               poll=Mock(return_value=None), terminate=Mock())

    def decode(self, process):
        with patch.object(vision.subprocess, "Popen", return_value=process):
            return list(vision.read_frames(Path("synthetic.mp4"), 10, 2, 1))

    def test_nonzero_decoder_exit_never_counts_as_success(self):
        process = self.process([bytes(range(6)), b""], returncode=1)
        with self.assertRaisesRegex(RuntimeError, "decod"):
            self.decode(process)
        process.stdout.close.assert_called_once()
        process.wait.assert_called_once()

    def test_partial_frame_at_eof_never_silently_truncates(self):
        process = self.process([b"\x00\x01\x02", b"", b""])
        with self.assertRaisesRegex(RuntimeError, "frame"):
            self.decode(process)
        process.stdout.close.assert_called_once()

    def test_short_reads_are_assembled_without_losing_frames(self):
        process = self.process([b"\x00\x01", b"\x02", b"\x03\x04\x05", b"\x06\x07\x08\x09\x0a\x0b", b""])
        frames = self.decode(process)
        self.assertEqual([time for time, _ in frames], [0.0, 0.1])
        np.testing.assert_array_equal(frames[0][1], np.arange(6, dtype=np.uint8).reshape(1, 2, 3))
        np.testing.assert_array_equal(frames[1][1], np.arange(6, 12, dtype=np.uint8).reshape(1, 2, 3))
        process.terminate.assert_not_called()

    def test_empty_decode_is_not_a_successful_observation(self):
        process = self.process([b""])
        with self.assertRaisesRegex(RuntimeError, "frames"):
            self.decode(process)

    def test_closing_consumer_terminates_decoder_and_reaps_process(self):
        process = self.process([bytes(range(6))])
        with patch.object(vision.subprocess, "Popen", return_value=process):
            frames = vision.read_frames(Path("synthetic.mp4"), 10, 2, 1)
            next(frames)
            frames.close()
        process.stdout.close.assert_called_once()
        process.terminate.assert_called_once()
        process.wait.assert_called_once()

    def test_complete_frames_keep_existing_sampling_times(self):
        process = self.process([bytes(6), bytes([1]) * 6, bytes([2]) * 6, b""])
        frames = self.decode(process)
        self.assertEqual([time for time, _ in frames], [0.0, 0.1, 0.2])
        self.assertEqual([int(image[0, 0, 0]) for _, image in frames], [0, 1, 2])

    def test_pipe_read_failure_reaps_decoder_without_hiding_error(self):
        process = self.process([OSError("read failed")])
        with self.assertRaisesRegex(OSError, "read failed"):
            self.decode(process)
        process.stdout.close.assert_called_once()
        process.terminate.assert_called_once()
        process.wait.assert_called_once()

    def test_early_close_does_not_terminate_an_exited_decoder(self):
        process = self.process([bytes(6)])
        process.poll.return_value = 0
        with patch.object(vision.subprocess, "Popen", return_value=process):
            frames = vision.read_frames(Path("synthetic.mp4"), 10, 2, 1)
            next(frames)
            frames.close()
        process.terminate.assert_not_called()
        process.wait.assert_called_once()


if __name__ == "__main__":
    unittest.main()
