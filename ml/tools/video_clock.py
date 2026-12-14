"""Conservative checks on OpenCV's decoded-frame clock, not VFR resampling."""

import math

import cv2


def _finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def frame_clock_matches(timestamp_ms, frame_index, fps):
    """Allow timestamp-reporting roundoff, but reject an inconsistent native grid."""
    if not all(_finite_number(value) for value in (timestamp_ms, frame_index, fps)):
        return False
    if timestamp_ms < 0 or frame_index < 0 or frame_index != int(frame_index) or fps <= 0:
        return False
    return math.isclose(timestamp_ms / 1000, frame_index / fps, rel_tol=1e-9, abs_tol=0.001)


def capture_clock_matches(capture, requested_seconds=None):
    """Check the last decoded frame; POS_FRAMES points to the next frame."""
    next_frame = capture.get(cv2.CAP_PROP_POS_FRAMES)
    if not _finite_number(next_frame) or next_frame < 1:
        return False
    timestamp_ms, fps = capture.get(cv2.CAP_PROP_POS_MSEC), capture.get(cv2.CAP_PROP_FPS)
    if not frame_clock_matches(timestamp_ms, next_frame - 1, fps):
        return False
    if requested_seconds is None:
        return True
    if not _finite_number(requested_seconds) or requested_seconds < 0:
        return False
    return abs(timestamp_ms / 1000 - requested_seconds) <= 0.5 / fps + 0.001
