"""Frozen synthetic CPU comparison of actual worker and installed YOLOX transforms."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import importlib.metadata
import inspect
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback

from local_detector_baseline import (
    CATEGORIES, CUTOFFS, ML, digest, evaluate, file_record, validate_coco,
    validate_predictions, verify_manifest, write_new,
)


BASELINE = ML / "data/labels/local_detector_baseline_20261112"
BASELINE_SHA = "4b8991eb63c17edba2a2647bdf62399b65873e843703ba116c0d7398723355c2"
OUTPUT = ML / "data/labels/preprocess_parity_20261129"
SYNTHETIC_OUTPUT = ML / "data/labels/preprocess_parity_synthetic_20261130"
EXPECTED_IDS = [802, 803, 804, 805, 806, 807, 809, 810]
ARMS = ("reference", "worker")
THREAD_ENV = {name: "4" for name in (
    "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS",
)}
LIMITATIONS = (
    "Eight sorted existing Menlo CURRENT44 development/checkpoint-selection stills; "
    "historical training membership unknown. Output parity and existing-label agreement "
    "are not accuracy, generalization, CUDA/FP16/batch/video/tracker equivalence, or "
    "proof of live deployment checkpoint identity. No production change is authorized."
)


def select_images(baseline):
    images = sorted(baseline["images"], key=lambda image: image["id"])[:8]
    if [image["id"] for image in images] != EXPECTED_IDS:
        raise ValueError("Predetermined lowest-eight baseline IDs changed")
    return images


def verify_record(record):
    current = file_record(record["path"])
    if any(current[key] != record[key] for key in ("path", "size_bytes", "sha256")):
        raise ValueError(f"Bound input changed: {record['path']}")


def dependencies():
    sys.path.insert(0, str(ML.parent))
    import cv2
    import numpy as np
    import torch
    import torchvision
    import yolox
    from worker import vision
    from yolox.data import data_augment

    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    torch.manual_seed(0)
    cv2.setNumThreads(1)
    return cv2, np, torch, torchvision, yolox, vision, data_augment


def freeze(output):
    manifest_path = BASELINE / "manifest.json"
    if digest(manifest_path) != BASELINE_SHA:
        raise ValueError("Baseline manifest does not match independently pinned hash")
    baseline = json.loads(manifest_path.read_text())
    result = json.loads((BASELINE / "result.json").read_text())
    if (result["status"] != "complete" or not result["provenance_verified_after"] or
            result["manifest_sha256"] != BASELINE_SHA):
        raise ValueError("Expected complete historically verified baseline")
    images = select_images(baseline)
    for record in [baseline["checkpoint"], baseline["annotations"], *images]:
        verify_record(record)
    annotation_path = BASELINE / "annotations.json"
    if digest(annotation_path) != baseline["annotations"]["sha256"]:
        raise ValueError("Frozen annotation copy differs from baseline")
    coco = json.loads(annotation_path.read_text())
    all_images = validate_coco(coco)
    if len(all_images) != 44 or any(
            any(all_images[image["id"]][key] != image[key]
                for key in ("file_name", "width", "height")) for image in images):
        raise ValueError("Baseline image membership/metadata differs")
    protocol = baseline["protocol"]
    expected = {"input_size": 960, "num_classes": 4, "architecture": "yolox-m",
                "score_floor": 0.1, "class_cutoffs": CUTOFFS, "nms": 0.45,
                "class_agnostic": False}
    if any(protocol[key] != value for key, value in expected.items()):
        raise ValueError("Pinned baseline protocol differs")
    drift = []
    for record in baseline["files"]:
        try:
            verify_record(record)
        except (ValueError, OSError) as exception:
            drift.append({"path": record["path"], "reason": str(exception),
                          "historical_sha256": record["sha256"]})
    cv2, np, torch, torchvision, yolox, vision, augment = dependencies()
    sources = [Path(__file__), Path(__file__).with_name("test_preprocess_parity_eval.py"),
               Path(__file__).with_name("local_detector_baseline.py"),
               Path(__file__).with_name("detector_report.py"), Path(vision.__file__),
               Path(inspect.getfile(torch.nn.functional.interpolate))]
    sources += sorted(Path(yolox.__file__).parent.rglob("*.py"))
    for module in (cv2, np, torch, torchvision):
        sources.append(Path(module.__file__))
        sources += sorted(Path(module.__file__).parent.glob("*.so"))
    sources += [manifest_path, BASELINE / "result.json", annotation_path,
                Path(baseline["annotations"]["path"]), Path(baseline["checkpoint"]["path"])]
    sources += [Path(image["path"]) for image in images]
    versions = {name: importlib.metadata.version(name)
                for name in ("torch", "torchvision", "numpy", "yolox", "supervision")}
    versions["cv2"] = cv2.__version__
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "baseline_manifest_sha256": BASELINE_SHA, "historical_source_drift": drift,
        "checkpoint": baseline["checkpoint"], "annotations": file_record(annotation_path),
        "images": images, "selection": "lowest eight numeric baseline IDs, fixed before outcomes",
        "protocol": {**expected, "device": "cpu", "dtype": "float32", "batch_size": 1,
                     "threads": 4, "interop_threads": 1, "opencv_threads": 1,
                     "seed": 0, "hard_child_wall_seconds": 180,
                     "arm_order": list(ARMS), "restore": "nominal ratio, xywh, no clipping",
                     "score": "Python float objectness * class confidence (baseline convention)",
                     "serialization": "torch.load(weights_only=True, map_location='cpu')",
                     "pairing": "same class, confidence-first worker to reference, IoU >= 0.5"},
        "transforms": {
            "worker": inspect.getsource(vision.preprocess),
            "reference_preproc": inspect.getsource(augment.preproc),
            "reference_ValTransform": inspect.getsource(augment.ValTransform),
            "reference_arguments": "ValTransform(legacy=False), square (960, 960)"},
        "versions": versions,
        "runtime": {"python": sys.version, "executable": sys.executable,
                    "platform": platform.platform(), "thread_environment": THREAD_ENV},
        "limitations": LIMITATIONS,
        "files": [file_record(path) for path in dict.fromkeys(sources)],
    }
    write_new(output / "manifest.json", manifest)
    (output / "manifest.json").chmod(0o444)
    verify_manifest(manifest)
    return manifest, digest(output / "manifest.json")


def difference(reference, worker):
    import numpy as np

    if reference.shape != worker.shape:
        raise ValueError("Compared array shapes differ")
    if not np.isfinite(reference).all() or not np.isfinite(worker).all():
        raise ValueError("Nonfinite comparison")
    absolute = np.abs(reference.astype(np.float64) - worker.astype(np.float64))
    return {"shape": list(reference.shape), "elements": int(absolute.size),
            "changed": int(np.count_nonzero(absolute)),
            "mean_abs": float(absolute.mean()), "max_abs": float(absolute.max()),
            "rms": float(np.sqrt(np.mean(absolute ** 2)))}


def tensor_evidence(frame, size, vision, augment):
    import hashlib
    import numpy as np

    reference, _ = augment.ValTransform(legacy=False)(frame, None, (size, size))
    worker, ratio = vision.preprocess([frame], size, "cpu")
    worker = worker.numpy()[0]
    expected_ratio = min(size / frame.shape[0], size / frame.shape[1])
    if ratio != expected_ratio:
        raise ValueError("Resize ratio differs")
    height, width = (int(dimension * ratio) for dimension in frame.shape[:2])
    mask = np.ones((size, size), dtype=bool)
    mask[:height, :width] = False
    evidence = {
        "ratio": ratio, "resized_hw": [height, width],
        "full": difference(reference, worker),
        "resized": difference(reference[:, :height, :width], worker[:, :height, :width]),
        "pad_elements": int(mask.sum()) * 3,
        "pad_exact_114_both": bool(np.all(reference[:, mask] == 114) and
                                   np.all(worker[:, mask] == 114)),
        "sha256": {name: hashlib.sha256(array.tobytes()).hexdigest()
                   for name, array in zip(ARMS, (reference, worker))},
    }
    return reference, worker, evidence


def predictions_from_rows(rows, image_id, ratio):
    predictions = []
    for left, top, right, bottom, objectness, confidence, category in rows:
        if category != int(category) or int(category) not in CATEGORIES:
            raise ValueError("Unknown model class")
        category = int(category)
        score = objectness * confidence
        if score >= CUTOFFS[CATEGORIES[category]]:
            predictions.append({"image_id": image_id, "category_id": category, "score": score,
                                "bbox": [left / ratio, top / ratio,
                                         (right - left) / ratio, (bottom - top) / ratio]})
    return predictions


def compare_predictions(reference, worker):
    from detector_report import iou

    used, pairs, only_worker = set(), [], []
    for prediction in sorted(worker, key=lambda item: -item["score"]):
        candidates = [(iou(prediction["bbox"], other["bbox"]), index)
                      for index, other in enumerate(reference) if index not in used and
                      other["category_id"] == prediction["category_id"] and
                      other["image_id"] == prediction["image_id"]]
        overlap, index = max(candidates, default=(0, -1))
        if overlap < 0.5:
            only_worker.append(prediction)
            continue
        used.add(index)
        other = reference[index]
        pairs.append({"reference": other, "worker": prediction, "iou": overlap,
                      "score_delta": prediction["score"] - other["score"],
                      "bbox_xywh_delta": [new - old for new, old in
                                          zip(prediction["bbox"], other["bbox"])]})
    return {"pairs": pairs, "worker_only": only_worker,
            "reference_only": [item for index, item in enumerate(reference) if index not in used]}


def child(output):
    cv2, np, torch, _, _, vision, augment = dependencies()
    from yolox.exp import get_exp
    from yolox.utils import postprocess

    manifest = json.loads((output / "manifest.json").read_text())
    verify_manifest(manifest)
    coco = json.loads(Path(manifest["annotations"]["path"]).read_text())
    state = torch.load(manifest["checkpoint"]["path"], map_location="cpu", weights_only=True)
    if state["num_classes"] != 4 or state["input_size"] != 960:
        raise ValueError("Checkpoint metadata disagrees with frozen protocol")
    experiment = get_exp(None, "yolox-m")
    experiment.num_classes = 4
    model = experiment.get_model()
    model.load_state_dict(state["model"], strict=True)
    model = model.cpu().float().eval()
    for image in manifest["images"]:
        started = time.monotonic()
        frame = cv2.imread(image["path"])
        if frame is None or frame.shape != (image["height"], image["width"], 3):
            raise ValueError("Image decode/dimensions changed")
        reference, worker, evidence = tensor_evidence(frame, 960, vision, augment)
        raw_outputs, predictions, timings = {}, {}, {}
        for arm, array in zip(ARMS, (reference, worker)):
            arm_started = time.monotonic()
            with torch.inference_mode():
                raw = model(torch.from_numpy(array).unsqueeze(0))
                raw_outputs[arm] = raw.cpu().numpy().copy()
                detected = postprocess(raw.clone(), 4, conf_thre=0.1, nms_thre=0.45,
                                       class_agnostic=False)[0]
            rows = [] if detected is None else detected.cpu().tolist()
            predictions[arm] = predictions_from_rows(rows, image["id"], evidence["ratio"])
            validate_predictions(coco, predictions[arm], [image["id"]])
            timings[arm] = time.monotonic() - arm_started
            write_new(output / f"{image['id']}_{arm}.json",
                      {"image_id": image["id"], "predictions": predictions[arm],
                       "post_nms_rows_before_cutoffs": rows, "seconds": timings[arm]})
        np.savez_compressed(output / f"{image['id']}_raw.npz", **raw_outputs)
        payload = {"image_id": image["id"], "tensor": evidence,
                   "raw_output": difference(raw_outputs["reference"], raw_outputs["worker"]),
                   "raw_box_xywh": difference(raw_outputs["reference"][..., :4],
                                              raw_outputs["worker"][..., :4]),
                   "raw_probabilities": difference(raw_outputs["reference"][..., 4:],
                                                   raw_outputs["worker"][..., 4:]),
                   "comparison": compare_predictions(predictions["reference"], predictions["worker"]),
                   "timings": timings, "pair_seconds": time.monotonic() - started}
        write_new(output / f"{image['id']}_pair.json", payload)
        print(f"Completed pair id={image['id']} seconds={payload['pair_seconds']:.3f}", flush=True)


def run(output):
    output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    manifest, manifest_sha, failure, child_wall, returncode = None, None, None, None, None
    try:
        manifest, manifest_sha = freeze(output)
        print(f"Frozen IDs: {EXPECTED_IDS}; manifest SHA256: {manifest_sha}", flush=True)
        command = [sys.executable, str(Path(__file__).resolve()), "--child", "--output", str(output)]
        with (output / "child.log").open("x") as log:
            child_started = time.monotonic()
            process = subprocess.Popen(command, env={**os.environ, **THREAD_ENV,
                                                     "CUDA_VISIBLE_DEVICES": ""},
                                       stdout=log, stderr=subprocess.STDOUT)
            try:
                returncode = process.wait(timeout=180)
            except subprocess.TimeoutExpired:
                process.kill()
                returncode = process.wait()
                failure = {"type": "TimeoutExpired", "message": "180s hard watchdog killed child; no retry"}
            child_wall = time.monotonic() - child_started
        if returncode != 0 and failure is None:
            failure = {"type": "ChildFailure", "returncode": returncode, "message": "See child.log; no retry"}
    except Exception as exception:
        failure = {"type": type(exception).__name__, "message": str(exception),
                   "traceback": traceback.format_exc()}
    verified = False
    if manifest is not None:
        try:
            verify_manifest(manifest)
            if digest(output / "manifest.json") != manifest_sha:
                raise ValueError("Manifest changed")
            verified = True
        except Exception as exception:
            failure = {"type": type(exception).__name__, "message": str(exception)}
    pairs = [json.loads(path.read_text()) for image_id in EXPECTED_IDS
             if (path := output / f"{image_id}_pair.json").exists()]
    processed = [pair["image_id"] for pair in pairs]
    predictions = {arm: [prediction for image_id in processed for prediction in
                        json.loads((output / f"{image_id}_{arm}.json").read_text())["predictions"]]
                   for arm in ARMS}
    agreements = {}
    if verified and processed:
        coco = json.loads(Path(manifest["annotations"]["path"]).read_text())
        agreements = {arm: evaluate(coco, predictions[arm], processed)[0] for arm in ARMS}
    artifact_paths = sorted(path for path in output.iterdir() if path.is_file())
    result = {"status": "complete" if verified and not failure and processed == EXPECTED_IDS
              else "partial" if processed else "skipped_or_failed", "failure": failure,
              "manifest_sha256": manifest_sha, "provenance_verified_after": verified,
              "processed_pair_ids": processed,
              "unprocessed_pair_ids": [image_id for image_id in EXPECTED_IDS if image_id not in processed],
              "child_wall_seconds": child_wall, "child_returncode": returncode,
              "total_seconds": time.monotonic() - started, "command": sys.argv,
              "pairs": pairs, "agreement_not_accuracy": agreements if verified else {},
              "limitations": LIMITATIONS, "artifacts": [file_record(path) for path in artifact_paths]}
    write_new(output / "result.json", result)
    print(json.dumps({key: result[key] for key in (
        "status", "failure", "processed_pair_ids", "child_wall_seconds", "provenance_verified_after")}, indent=2))
    return 0 if result["status"] == "complete" else 1


def synthetic_cases(np):
    generator = np.random.default_rng(123)
    cases = []
    for height, width, size in [(7, 11, 16), (11, 7, 16), (17, 29, 8),
                                (29, 17, 8), (13, 13, 8), (8, 8, 8), (107, 191, 960)]:
        frame = generator.integers(0, 256, (height, width, 3), dtype=np.uint8)
        cases.append((f"random_{height}x{width}_to_{size}", frame, size))
    cases.append(("constant_bgr", np.full((5, 9, 3), [11, 83, 241], dtype=np.uint8), 13))
    frame = np.zeros((4, 4, 3), dtype=np.uint8)
    frame[::2, ::2] = 1
    cases.append(("quarter_quantization", frame, 2))
    return cases


def run_synthetic(output):
    output.mkdir(parents=True, exist_ok=False)
    cv2, np, torch, torchvision, yolox, vision, augment = dependencies()
    cases = synthetic_cases(np)
    inputs = []
    for name, frame, size in cases:
        input_path = output / f"{name}.npy"
        with input_path.open("xb") as handle:
            np.save(handle, frame, allow_pickle=False)
        input_path.chmod(0o444)
        inputs.append({"name": name, "shape": list(frame.shape), "size": size,
                       "file": file_record(input_path)})
    sources = [Path(__file__), Path(__file__).with_name("test_preprocess_parity_eval.py"),
               Path(__file__).with_name("local_detector_baseline.py"), Path(vision.__file__),
               Path(inspect.getfile(torch.nn.functional.interpolate)),
               BASELINE / "manifest.json", BASELINE / "result.json",
               ML / "docs/local_detector_baseline.md"]
    sources += sorted(Path(yolox.__file__).parent.rglob("*.py"))
    for module in (cv2, np, torch, torchvision):
        sources.append(Path(module.__file__))
        sources += sorted(Path(module.__file__).parent.glob("*.so"))
    sources += [Path(item["file"]["path"]) for item in inputs]
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(), "mode": "synthetic_only",
        "inference": "Not attempted on resume: unused prior budget cannot be established",
        "inputs": inputs, "files": [file_record(path) for path in dict.fromkeys(sources)],
        "versions": {name: importlib.metadata.version(name) for name in
                     ("numpy", "torch", "torchvision", "yolox", "supervision")},
        "cv2_version": cv2.__version__, "python": sys.version,
        "executable": sys.executable, "platform": platform.platform(),
        "threads": {"torch": torch.get_num_threads(),
                    "interop": torch.get_num_interop_threads(), "opencv": cv2.getNumThreads()},
        "protocol": "uint8 HWC BGR; square target; ValTransform(legacy=False); worker CPU float32",
        "transforms": {"reference": inspect.getsource(augment.ValTransform),
                       "preproc": inspect.getsource(augment.preproc),
                       "worker": inspect.getsource(vision.preprocess)},
        "limitations": "Synthetic numerical parity only; not accuracy, inference output parity, "
                        "CUDA/FP16 equivalence, or deployment checkpoint identity.",
    }
    write_new(output / "manifest.json", manifest)
    (output / "manifest.json").chmod(0o444)
    manifest_sha = digest(output / "manifest.json")
    results, failure, verified = [], None, False
    try:
        verify_manifest(manifest)
        for item in inputs:
            frame = np.load(item["file"]["path"], allow_pickle=False)
            reference, worker, evidence = tensor_evidence(frame, item["size"], vision, augment)
            payload = {"name": item["name"], "input_shape": list(frame.shape),
                       "size": item["size"], "dtype": str(worker.dtype),
                       "reference_contiguous": bool(reference.flags.c_contiguous),
                       "worker_contiguous": bool(worker.flags.c_contiguous), **evidence}
            write_new(output / f"{item['name']}_result.json", payload)
            results.append(payload)
        verify_manifest(manifest)
        if digest(output / "manifest.json") != manifest_sha:
            raise ValueError("Synthetic manifest changed")
        verified = True
    except Exception as exception:
        failure = {"type": type(exception).__name__, "message": str(exception)}
    result = {"status": "complete" if verified else "partial_or_failed", "failure": failure,
              "mode": "synthetic_only", "inference_attempted_on_resume": False,
              "manifest_sha256": manifest_sha, "provenance_verified_after": verified,
              "cases": results, "limitations": manifest["limitations"]}
    write_new(output / "result.json", result)
    print(json.dumps(result, indent=2))
    return 0 if verified else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=SYNTHETIC_OUTPUT)
    parser.add_argument("--synthetic", action="store_true", required=True,
                        help="Synthetic-only resume; model inference is intentionally disabled")
    args = parser.parse_args()
    return run_synthetic(args.output)


if __name__ == "__main__":
    raise SystemExit(main())
