"""Export labeled frames from local Label Studio into a training dataset.

Usage (with ml/tools/labelstudio.sh running):
    ml/.venv-labelstudio/bin/python ml/tools/export_dataset.py

Writes ml/data/dataset/ (gitignored, the film shows minors):
    train2017/, val2017/                 images, split by game using ml/games.yaml
    annotations/instances_*.json         COCO boxes, which YOLOX trains on
    labels/train2017/, labels/val2017/   the same boxes in YOLO .txt format
Frames listed in ml/exclude_frames.yaml and frames that were skipped are left out.
Existing output directories are never replaced. Use --output for a new snapshot.
Empty labels require --reviewed-negative-task-id after human completeness review.
"""

import argparse
import hashlib
import io
import json
import math
import shutil
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import yaml

from labelstudio_setup import ML, PROJECT_TITLE, URL, login

OUT = ML / "data" / "dataset"
FRAMES = ML / "data" / "frames"
SPLIT_DIR = {"train": "train2017", "eval": "val2017"}


def split_of(game: dict, rel: str) -> str:
    """Require whole-game splits; a time boundary does not make an unseen game."""
    if game.get("split") not in SPLIT_DIR:
        raise ValueError(f"{game.get('id')}: split must be train or eval, not mixed")
    return game["split"]


def digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def encode(value) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def export_dataset(tasks, names, game_records, excluded, frames, output,
                   reviewed_negative_ids=(), config_bytes=None):
    """Validate an offline snapshot, then write exclusively into a NEW directory.

    Empty submissions require explicit human-reviewed task IDs. Nonempty labels
    still require human completeness review; geometry cannot prove completeness.
    """
    from PIL import Image

    frames, output = Path(frames).resolve(), Path(output)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Refusing to replace dataset: {output}")
    expected_names = {0: "ball", 1: "player", 2: "referee", 3: "rim"}
    if names != expected_names or any(type(key) is not int for key in names):
        raise ValueError("Class IDs must remain 0:ball, 1:player, 2:referee, 3:rim (trainer contract)")
    names = dict(sorted(names.items()))
    class_id = {name: index for index, name in names.items()}
    games, groups = {}, {}
    for game in game_records:
        game_id = game["id"]
        if game_id in games:
            raise ValueError(f"Duplicate game ID: {game_id}")
        split = split_of(game, "")
        for group in (("group", game.get("group_id", game_id)),
                      ("file", str((ML.parent / game["file"]).resolve())) if game.get("file") else ("id", game_id)):
            if group in groups and groups[group] != split:
                raise ValueError(f"Game/source group crosses splits: {group}")
            groups[group] = split
        games[game_id] = game
    reviewed = set(reviewed_negative_ids)
    excluded = set(excluded)
    if reviewed & excluded:
        raise ValueError("Reviewed negative IDs cannot also be excluded")
    coco = {split: {"images": [], "annotations": [],
                    "categories": [{"id": index, "name": name} for index, name in names.items()]}
            for split in SPLIT_DIR.values()}
    counts = {split: Counter() for split in SPLIT_DIR.values()}
    left_out, seen_ids, seen_paths, seen_names, hashes = Counter(), set(), set(), set(), {}
    records, used_negatives, files = [], set(), {}
    for task in sorted(tasks, key=lambda task: task["id"]):
        task_id = task["id"]
        if type(task_id) is not int or task_id < 0 or task_id in seen_ids:
            raise ValueError(f"Invalid/duplicate task ID: {task_id}")
        seen_ids.add(task_id)
        if task_id in excluded:
            left_out["exclude list"] += 1
            continue
        done = [annotation for annotation in task.get("annotations", []) if not annotation.get("was_cancelled")]
        if not done:
            left_out["skipped"] += 1
            continue
        if len(done) != 1:
            raise ValueError(f"Task {task_id}: ambiguous completed annotations; resolve before export")
        annotation = done[0]
        results = annotation.get("result")
        if not isinstance(results, list):
            raise ValueError(f"Task {task_id}: missing annotation result list")
        if any(result.get("type") != "rectanglelabels" for result in results):
            raise ValueError(f"Task {task_id}: unsupported annotation result (not a negative)")
        if not results:
            if task_id not in reviewed:
                raise ValueError(f"Task {task_id}: empty labels require explicit reviewed-negative approval")
            used_negatives.add(task_id)
        elif task_id in reviewed:
            raise ValueError(f"Task {task_id}: reviewed negative has boxes")
        query = parse_qs(urlsplit(task["data"]["image"]).query)
        paths = query.get("d", [])
        if len(paths) != 1 or not paths[0].startswith("frames/"):
            raise ValueError(f"Task {task_id}: expected local frames URL")
        rel = paths[0][len("frames/"):]
        relative = Path(rel)
        if relative.is_absolute() or ".." in relative.parts or len(relative.parts) != 2:
            raise ValueError(f"Task {task_id}: unsafe frame path {rel}")
        game_id = relative.parts[0]
        if game_id not in games:
            raise ValueError(f"Task {task_id}: unknown game {game_id}")
        split = SPLIT_DIR[split_of(games[game_id], rel)]
        source = (frames / relative).resolve()
        if not source.is_relative_to(frames):
            raise ValueError(f"Task {task_id}: frame escapes source directory")
        name = rel.replace("/", "__")
        label_name = f"labels/{split}/{Path(name).stem}.txt"
        if source in seen_paths or name in seen_names or label_name in files:
            raise ValueError(f"Task {task_id}: duplicate frame or output filename")
        seen_paths.add(source)
        seen_names.add(name)
        content = source.read_bytes()
        image_hash = digest(content)
        if image_hash in hashes and hashes[image_hash] != split:
            raise ValueError(f"Task {task_id}: identical image bytes cross splits")
        hashes[image_hash] = split
        with Image.open(io.BytesIO(content)) as image:
            image.load()
            width, height = image.size
            if image.getexif().get(274, 1) != 1:
                raise ValueError(f"Task {task_id}: EXIF orientation must be normalized before labeling")
        coco[split]["images"].append({"id": task_id, "file_name": name, "width": width, "height": height})
        lines = []
        for box in sorted(results, key=lambda box: encode(box)):
            value = box["value"]
            labels = value.get("rectanglelabels")
            if not isinstance(labels, list) or len(labels) != 1 or labels[0] not in class_id:
                raise ValueError(f"Task {task_id}: expected exactly one known class per box")
            if box.get("original_width") != width or box.get("original_height") != height:
                raise ValueError(f"Task {task_id}: annotation dimensions disagree with decoded image")
            coordinates = [value.get(key) for key in ("x", "y", "width", "height")]
            if any(type(number) not in (int, float) or not math.isfinite(number) for number in coordinates):
                raise ValueError(f"Task {task_id}: non-finite or nonnumeric coordinates")
            x, y, box_width, box_height = coordinates
            if (x < 0 or y < 0 or box_width <= 0 or box_height <= 0
                    or x + box_width > 100 or y + box_height > 100):
                raise ValueError(f"Task {task_id}: box outside image or non-positive size")
            if value.get("rotation", 0) != 0 or box.get("image_rotation", 0) != 0:
                raise ValueError(f"Task {task_id}: rotated rectangles are unsupported")
            category = class_id[labels[0]]
            bbox = [x * width / 100, y * height / 100, box_width * width / 100, box_height * height / 100]
            coco[split]["annotations"].append({
                "id": len(coco[split]["annotations"]) + 1, "image_id": task_id,
                "category_id": category, "bbox": bbox, "area": bbox[2] * bbox[3], "iscrowd": 0,
            })
            lines.append(f"{category} " + " ".join(format(number, ".12g") for number in
                         ((x + box_width / 2) / 100, (y + box_height / 2) / 100, box_width / 100, box_height / 100)))
            counts[split][names[category]] += 1
        counts[split]["frames"] += 1
        files[f"{split}/{name}"] = content
        files[label_name] = ("\n".join(lines) + ("\n" if lines else "")).encode()
        records.append({"task_id": task_id, "annotation_id": annotation.get("id"),
                        "annotation_sha256": digest(encode(annotation)), "source": rel,
                        "game_id": game_id, "group_id": games[game_id].get("group_id", game_id),
                        "split": split, "image_sha256": image_hash, "reviewed_negative": not results})
    if reviewed != used_negatives:
        raise ValueError(f"Unused reviewed-negative IDs: {sorted(reviewed - used_negatives)}")
    for split, data in coco.items():
        files[f"annotations/instances_{split}.json"] = encode(data)
    files["source_tasks.json"] = encode(sorted(tasks, key=lambda task: task["id"]))
    configuration = config_bytes if config_bytes is not None else {
        "classes.yaml": encode(names), "games.yaml": encode(game_records), "exclude_frames.yaml": encode(sorted(excluded))}
    for name, content in configuration.items():
        files[f"provenance/{name}"] = content
    files["provenance/export_dataset.py"] = Path(__file__).read_bytes()
    files["manifest.json"] = encode({"schema_version": 1, "images": records,
        "reviewed_negative_task_ids": sorted(reviewed), "left_out": dict(left_out),
        "files_sha256": {name: digest(content) for name, content in sorted(files.items())}})
    output.mkdir(parents=True, exist_ok=False)
    try:
        for split in SPLIT_DIR.values():
            (output / split).mkdir()
            (output / "labels" / split).mkdir(parents=True)
        for name, content in files.items():
            destination = output / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
    except BaseException:
        shutil.rmtree(output)
        raise
    return counts, left_out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--reviewed-negative-task-id", type=int, action="append", default=[])
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        raise FileExistsError(f"Refusing to replace dataset: {args.output}")
    config = {name: (ML / name).read_bytes() for name in ("classes.yaml", "games.yaml", "exclude_frames.yaml")}
    names = yaml.safe_load(config["classes.yaml"])["names"]
    games = yaml.safe_load(config["games.yaml"])["games"]
    excluded = set((yaml.safe_load(config["exclude_frames.yaml"]) or {}).get("exclude") or {})

    s = login()
    response = s.get(f"{URL}/api/projects", params={"title": PROJECT_TITLE})
    response.raise_for_status()
    projects = response.json()
    projects = projects.get("results", projects) if isinstance(projects, dict) else projects
    pid = next(p for p in projects if p["title"] == PROJECT_TITLE)["id"]
    r = s.get(f"{URL}/api/projects/{pid}/export", params={"exportType": "JSON", "download_all_tasks": "false"})
    r.raise_for_status()
    tasks = r.json()

    counts, left_out = export_dataset(tasks, names, games, excluded, FRAMES, args.output,
                                     args.reviewed_negative_task_id, config)
    for split in SPLIT_DIR.values():
        c = counts[split]
        print(f"{split}: {c['frames']} frames, " + ", ".join(f"{n} {c[n]}" for n in names.values()))
    print("left out:", dict(left_out) or "none")
    print("wrote", args.output)


if __name__ == "__main__":
    main()
