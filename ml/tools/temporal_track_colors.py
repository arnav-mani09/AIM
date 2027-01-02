"""Offline time-local color diagnostic; not wired into worker attribution."""

import math
import statistics


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _triplet(value):
    if (not isinstance(value, (list, tuple)) or len(value) != 3
            or not all(_finite(channel) and 0 <= channel <= 255 for channel in value)):
        raise ValueError("Colors must be finite OpenCV Lab triplets in [0, 255]")
    return tuple(float(channel) for channel in value)


def temporal_color_group(samples, centers, *, as_of, lookback=2.0, min_samples=5):
    """Compare only unique observations in [as_of-lookback, as_of] to frozen centers.

    Samples are (timestamp, Lab triplet) pairs for one track. The existing half-L
    feature and quarter-gap abstention margin are retained. Centers can themselves
    use future observations: this bounds sample evidence, not the whole pipeline.
    An output group is color evidence, never a persistent player identity.
    """
    if not _finite(as_of) or as_of < 0 or not _finite(lookback) or lookback <= 0:
        raise ValueError("Time and lookback must be finite with nonnegative time and positive lookback")
    if type(min_samples) is not int or min_samples < 1:
        raise ValueError("Minimum sample count must be a positive integer")
    if not isinstance(centers, (list, tuple)) or len(centers) != 2:
        raise ValueError("Exactly two color centers are required")
    centers = [_triplet(center) for center in centers]
    selected = []
    seen = set()
    for sample in samples:
        if not isinstance(sample, (list, tuple)) or len(sample) != 2:
            raise ValueError("Samples must contain timestamp and color")
        stamp, color = sample
        if not _finite(stamp) or stamp < 0 or stamp in seen:
            raise ValueError("Sample timestamps must be finite, nonnegative and unique")
        seen.add(stamp)
        color = _triplet(color)
        if as_of - lookback <= stamp <= as_of:
            selected.append((stamp, color))
    selected.sort(key=lambda sample: sample[0])
    result = {"group": "unsure", "samples": len(selected), "color_lab": None,
              "first_time": selected[0][0] if selected else None,
              "last_time": selected[-1][0] if selected else None}
    if len(selected) < min_samples:
        return result
    median = tuple(statistics.median(sample[1][channel] for sample in selected)
                   for channel in range(3))
    result["color_lab"] = list(median)

    def distance(first, second):
        return math.sqrt(sum((weight * (left - right)) ** 2
                             for weight, left, right in zip((0.5, 1, 1), first, second)))

    gap = distance(*centers)
    distances = [distance(median, center) for center in centers]
    best = 0 if distances[0] <= distances[1] else 1
    if gap > 0 and distances[1 - best] - distances[best] >= 0.25 * gap:
        result["group"] = best
    return result
