"""Prepare unlabeled, source-bound Label Studio tasks from selected recording times."""

import argparse
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path
from urllib.parse import quote

try:
    from .recording_intake import source_fingerprint
except ImportError:
    from recording_intake import source_fingerprint


def validate_selection(game_id, seconds, duration):
    if not isinstance(game_id, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", game_id):
        raise ValueError("Game ID must be lowercase letters, digits and single hyphens")
    if not isinstance(seconds, list) or not 1 <= len(seconds) <= 100:
        raise ValueError("Select between one and 100 recording times")
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Source duration must be finite and positive")
    if any(type(second) not in (int, float) or not math.isfinite(second) or not 0 <= second < duration for second in seconds):
        raise ValueError("Selected times must be finite and inside the source recording")
    if len(set(seconds)) != len(seconds):
        raise ValueError("Duplicate selected recording times")
    return sorted(seconds)


def frame_task(game_id, filename, second, source_hash, frame_hash):
    return {"data": {
        "image": "/data/local-files/?d=" + quote(f"frames/{game_id}/{filename}", safe="/"),
        "game_id": game_id,
        "source_recording_second": second,
        "source_sha256": source_hash,
        "frame_sha256": frame_hash,
        "split": "train",
        "annotation_status": "unlabeled_requires_complete_review",
    }}


def prepare_tasks(intake_path, game_id, seconds, frames_root, output):
    from PIL import Image

    intake_path, frames_root, output = Path(intake_path), Path(frames_root), Path(output)
    raw = intake_path.read_bytes()
    intake = json.loads(raw)
    source = Path(intake["source_path"]).resolve(strict=True)
    times = validate_selection(game_id, seconds, float(intake["probe"]["format"]["duration"]))
    if intake.get("role") != "training_development" or intake.get("permission", {}).get("status") != "user_attested":
        raise ValueError("This tool requires a permission-recorded training/development intake")
    if source_fingerprint(source) != intake["source_sha256"]:
        raise ValueError("Source hash differs from the intake; do not use stale selections")
    frames = frames_root / game_id
    if frames.exists() or output.exists():
        raise FileExistsError("Refusing to overwrite frames or an annotation task package")
    before = source.stat()
    frames.mkdir(parents=True, exist_ok=False)
    output.mkdir(parents=True, exist_ok=False)
    status = {"status": "preparing", "role": "training_development", "source_sha256": intake["source_sha256"], "intake_sha256": hashlib.sha256(raw).hexdigest(), "game_id": game_id, "frames": [], "human_completeness_review": False}
    manifest_path = output / "manifest.json"
    manifest_path.write_text(json.dumps(status, indent=2) + "\n")
    tasks = []
    try:
        for index, second in enumerate(times):
            filename = f"recording-{index:03d}.jpg"
            destination = frames / filename
            subprocess.run(["ffmpeg", "-v", "error", "-ss", str(second), "-i", str(source), "-map", "0:v:0", "-frames:v", "1", "-an", "-q:v", "2", "-n", str(destination)], check=True)
            with Image.open(destination) as image:
                image.load()
                width, height = image.size
            frame_hash = source_fingerprint(destination)
            tasks.append(frame_task(game_id, filename, second, intake["source_sha256"], frame_hash))
            status["frames"].append({"filename": filename, "recording_second": second, "sha256": frame_hash, "width": width, "height": height})
        after = source.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
            raise ValueError("Source changed during extraction")
        payload = (json.dumps(tasks, indent=2, allow_nan=False) + "\n").encode()
        with (output / "tasks.json").open("xb") as stream:
            stream.write(payload)
        status.update(status="ready_for_annotation_not_training", tasks_sha256=hashlib.sha256(payload).hexdigest())
    except BaseException:
        status["status"] = "incomplete_do_not_import"
        manifest_path.write_text(json.dumps(status, indent=2) + "\n")
        raise
    manifest_path.write_text(json.dumps(status, indent=2) + "\n")
    return output / "tasks.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intake", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--game-id", required=True)
    parser.add_argument("--seconds", nargs="+", required=True, type=float)
    parser.add_argument("--frames-root", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "frames")
    args = parser.parse_args()
    print(prepare_tasks(args.intake, args.game_id, args.seconds, args.frames_root, args.output))


if __name__ == "__main__":
    main()
