"""Read-only video inventory and silent sparse coverage samples, not event labels."""

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path


def sample_times(duration, count):
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Duration must be finite and positive")
    if type(count) is not int or not 2 <= count <= 100:
        raise ValueError("Sample count must be between 2 and 100")
    last = max(0, duration - min(1, duration / 2))
    return sorted(set(round(last * index / (count - 1), 6) for index in range(count)))


def source_fingerprint(source):
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare(source, output, reported_speed=2.0, count=24, permission=None):
    if not math.isfinite(reported_speed) or reported_speed <= 0:
        raise ValueError("Reported playback speed must be finite and positive")
    source = Path(source).resolve(strict=True)
    output = Path(output).resolve()
    if not source.is_file():
        raise ValueError("Source must be a regular file")
    before = source.stat()
    probe = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_format", "-show_streams",
        "-of", "json", str(source),
    ]))
    if not any(stream.get("codec_type") == "video" for stream in probe.get("streams", [])):
        raise ValueError("Source contains no video stream")
    times = sample_times(float(probe["format"]["duration"]), count)
    output.mkdir(parents=True, exist_ok=False)
    manifest_path = output / "intake.json"
    manifest = {
        "status": "preparing",
        "source_path": str(source),
        "source_bytes": before.st_size,
        "source_sha256": source_fingerprint(source),
        "probe": probe,
        "role": "training_development",
        "permission": {"status": "user_attested" if permission else "not_recorded", "basis": permission},
        "reported_playback_speed": reported_speed,
        "constant_speed_verified": False,
        "coverage_verified": False,
        "sample_recording_seconds": times,
        "limitations": [
            "Sparse samples do not establish completeness or missing event counts",
            "No game-clock mapping or frame-aligned labels are inferred",
            "Reported speed must not be applied across stalls, seeks, or replays",
            "No audio, inference, training, or source modification",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    try:
        for index, second in enumerate(times):
            destination = output / f"sample-{index:03d}.jpg"
            subprocess.run([
                "ffmpeg", "-v", "error", "-ss", str(second), "-i", str(source),
                "-map", "0:v:0", "-frames:v", "1", "-an", "-vf", "scale=660:-2",
                "-n", str(destination),
            ], check=True)
            if not destination.is_file() or destination.stat().st_size == 0:
                raise ValueError(f"No sample frame produced at {second}s")
        after = source.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
            raise ValueError("Source changed during intake; discard these samples")
        manifest["status"] = "sampled_not_coverage_verified"
    except BaseException:
        manifest["status"] = "incomplete_do_not_use"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
        raise
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reported-speed", type=float, default=2.0)
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--permission-note")
    args = parser.parse_args()
    print(prepare(args.source, args.output, args.reported_speed, args.samples, args.permission_note))


if __name__ == "__main__":
    main()
