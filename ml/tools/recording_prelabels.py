"""Bounded offline detector drafts for source-bound recording annotation tasks.

No annotations, accuracy metrics, training, network calls or live service writes.
"""

import argparse
import copy
import json
import math
import signal
import time
from pathlib import Path
from urllib.parse import quote

try:
    from .recording_intake import source_fingerprint
except ImportError:
    from recording_intake import source_fingerprint


CUTOFFS = {"ball": 0.20, "player": 0.10, "referee": 0.35, "rim": 0.50}


def validate_task_binding(task, record, game_id, source_hash):
    data = task.get("data", {})
    expected_url = "/data/local-files/?d=" + quote(f"frames/{game_id}/{record['filename']}", safe="/")
    if task.get("annotations") or task.get("predictions"):
        raise ValueError("Expected untouched unlabeled tasks")
    expected = {"image": expected_url, "game_id": game_id, "frame_sha256": record["sha256"], "source_sha256": source_hash, "source_recording_second": record["recording_second"]}
    if any(data.get(key) != value for key, value in expected.items()):
        raise ValueError("Task URL, source time and frame identity must match the prepared manifest")


def validate_rectangles(results):
    for rectangle in results:
        value = rectangle["value"]
        if value["rectanglelabels"] not in [[name] for name in CUTOFFS]:
            raise ValueError("Unknown draft category")
        coordinates = [value[key] for key in ("x", "y", "width", "height")]
        if any(type(number) not in (int, float) or not math.isfinite(number) for number in coordinates):
            raise ValueError("Nonfinite draft geometry")
        left, top, width, height = coordinates
        if left < 0 or top < 0 or width <= 0 or height <= 0 or left + width > 100.000001 or top + height > 100.000001:
            raise ValueError("Draft rectangle is outside the frame")
        score = rectangle["score"]
        if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Invalid draft confidence")


def deadline(signum, frame):
    raise TimeoutError("Offline draft inference time budget exhausted")


def run(package, frames_root, checkpoint, output, seconds=120):
    package, frames_root, checkpoint, output = map(Path, (package, frames_root, checkpoint, output))
    if type(seconds) is not int or not 1 <= seconds <= 300:
        raise ValueError("Inference wall-time budget must be 1–300 seconds")
    if output.exists():
        raise FileExistsError("Refusing to replace an existing prediction package")
    manifest_path, tasks_path = package / "manifest.json", package / "tasks.json"
    manifest = json.loads(manifest_path.read_text())
    tasks = json.loads(tasks_path.read_text())
    if manifest.get("status") != "ready_for_annotation_not_training" or manifest.get("role") != "training_development":
        raise ValueError("Expected a completed training/development annotation package")
    if source_fingerprint(tasks_path) != manifest["tasks_sha256"]:
        raise ValueError("Task package hash changed")
    if not 1 <= len(tasks) <= 100 or len(tasks) != len(manifest["frames"]):
        raise ValueError("Invalid annotation task membership")
    game_id = manifest["game_id"]
    if not isinstance(game_id, str) or "/" in game_id or "\\" in game_id or game_id in (".", ".."):
        raise ValueError("Invalid frame group")
    bindings = []
    for task, record in zip(tasks, manifest["frames"]):
        path = (frames_root / game_id / record["filename"]).resolve()
        if not path.is_relative_to(frames_root.resolve()) or source_fingerprint(path) != record["sha256"]:
            raise ValueError("Frame identity differs from the prepared package")
        validate_task_binding(task, record, game_id, manifest["source_sha256"])
        bindings.append((path, record))
    output.mkdir(parents=True, exist_ok=False)
    checkpoint_hash = source_fingerprint(checkpoint)
    run_path = output / "run.json"
    result = {
        "status": "running", "checkpoint_sha256": checkpoint_hash,
        "package_manifest_sha256": source_fingerprint(manifest_path),
        "tasks_sha256": manifest["tasks_sha256"],
        "source_sha256": manifest["source_sha256"],
        "tool_sha256": source_fingerprint(Path(__file__)),
        "draft_helper_sha256": source_fingerprint(Path(__file__).with_name("update_prelabels.py")),
        "class_cutoffs": CUTOFFS, "device": "cpu", "wall_budget_seconds": seconds,
        "processed_indices": [], "expected_tasks": len(tasks),
        "limitations": ["Predictions are not ground truth", "No detector or box-score accuracy measured", "CPU still-image preprocessing is not production GPU/video equivalence", "No human completeness review performed"],
    }
    run_path.write_text(json.dumps(result, indent=2) + "\n")
    started = time.monotonic()
    previous_handler = signal.signal(signal.SIGALRM, deadline)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        import cv2
        import torch
        from yolox.exp import get_exp
        from update_prelabels import detect

        torch.set_num_threads(4)
        torch.set_num_interop_threads(1)
        cv2.setNumThreads(1)
        result["threads_observed"] = {"torch_intra": torch.get_num_threads(), "torch_inter": torch.get_num_interop_threads(), "opencv_reported": cv2.getNumThreads()}
        state = torch.load(checkpoint, map_location="cpu", weights_only=True)
        if type(state.get("num_classes")) is not int or state["num_classes"] != 4 or state.get("input_size") != 960:
            raise ValueError("Expected a four-class 960-input AIM checkpoint")
        experiment = get_exp(None, "yolox-m")
        experiment.num_classes = 4
        model = experiment.get_model()
        model.load_state_dict(state["model"], strict=True)
        model = model.cpu().float().eval()
        names = {0: "ball", 1: "player", 2: "referee", 3: "rim"}
        predicted = []
        counts = {name: 0 for name in CUTOFFS}
        for index, (task, (path, record)) in enumerate(zip(tasks, bindings)):
            frame = cv2.imread(str(path))
            if frame is None or frame.shape[:2] != (record["height"], record["width"]):
                raise ValueError("Decoded frame dimensions differ from intake")
            rectangles = detect(experiment, model, 960, frame, names, CUTOFFS)
            validate_rectangles(rectangles)
            draft = copy.deepcopy(task)
            draft["predictions"] = [{"model_version": f"aim-detector-draft-{checkpoint_hash[:12]}", "result": rectangles}]
            predicted.append(draft)
            for rectangle in rectangles:
                counts[rectangle["value"]["rectanglelabels"][0]] += 1
            result["processed_indices"].append(index)
            print(f"Draft frame {index + 1}/{len(tasks)}: {len(rectangles)} boxes", flush=True)
        if source_fingerprint(checkpoint) != checkpoint_hash or source_fingerprint(manifest_path) != result["package_manifest_sha256"] or source_fingerprint(tasks_path) != result["tasks_sha256"]:
            raise ValueError("Prediction inputs changed during inference")
        if any(source_fingerprint(path) != record["sha256"] for path, record in bindings):
            raise ValueError("Frame bytes changed during inference")
        payload = json.dumps(predicted, indent=2, allow_nan=False) + "\n"
        with (output / "tasks-with-draft-predictions.json").open("x") as stream:
            stream.write(payload)
        result.update(status="drafts_complete_not_ground_truth", detection_counts=counts, predictions_sha256=source_fingerprint(output / "tasks-with-draft-predictions.json"))
    except BaseException as exception:
        result.update(status="failed_do_not_import", error_type=type(exception).__name__)
        raise
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        result["elapsed_seconds"] = time.monotonic() - started
        run_path.write_text(json.dumps(result, indent=2) + "\n")
    return run_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frames-root", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "frames")
    parser.add_argument("--seconds", type=int, default=120)
    args = parser.parse_args()
    print(run(args.package, args.frames_root, args.checkpoint, args.output, args.seconds))


if __name__ == "__main__":
    main()
