"""Bind partial model-assisted box decisions to immutable draft/frame evidence.

Produces a review ledger, never Label Studio annotations or training labels.
"""

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path

try:
    from .recording_prelabels import validate_rectangles, validate_task_binding
except ImportError:
    from recording_prelabels import validate_rectangles, validate_task_binding


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def validate_edit(decision, rectangle):
    target = decision.get("target_label")
    if decision.get("decision") == "relabel":
        if target not in ("ball", "player", "referee", "rim") or rectangle["value"]["rectanglelabels"] == [target]:
            raise ValueError("Relabel requires a different supported target label")
    elif "target_label" in decision:
        raise ValueError("Only relabel decisions may specify a target label")
    if decision.get("decision") == "resize":
        bounds = decision.get("bounds_pixels")
        if not isinstance(bounds, list) or len(bounds) != 4 or any(type(number) not in (int, float) or not math.isfinite(number) for number in bounds):
            raise ValueError("Resize requires four finite pixel bounds")
        left, top, right, bottom = bounds
        if not 0 <= left < right <= rectangle["original_width"] or not 0 <= top < bottom <= rectangle["original_height"]:
            raise ValueError("Resize bounds must lie inside the source frame")
    elif "bounds_pixels" in decision:
        raise ValueError("Only resize decisions may specify pixel bounds")


def added_rectangle(decision, width, height):
    if decision.get("label") not in ("ball", "player", "referee", "rim"):
        raise ValueError("Added rectangle requires a supported label")
    identity = decision.get("rectangle_id")
    if not isinstance(identity, str) or not identity.startswith("review-added-") or len(identity) <= len("review-added-"):
        raise ValueError("Added rectangles require a separate review-added identity")
    if any(type(number) is not int or number <= 0 for number in (width, height)):
        raise ValueError("Invalid addition source dimensions")
    rectangle = {"id": identity, "from_name": "label", "to_name": "image", "type": "rectanglelabels", "original_width": width, "original_height": height}
    validate_edit({"decision": "resize", "bounds_pixels": decision.get("bounds_pixels")}, rectangle)
    left, top, right, bottom = decision["bounds_pixels"]
    rectangle["value"] = {"x": left / width * 100, "y": top / height * 100, "width": (right - left) / width * 100, "height": (bottom - top) / height * 100, "rotation": 0, "rectanglelabels": [decision["label"]]}
    return rectangle


def build_review(package, drafts, decisions, frames_root):
    package, drafts, decisions, frames_root = map(Path, (package, drafts, decisions, frames_root))
    manifest_bytes = (package / "manifest.json").read_bytes()
    tasks_bytes = (package / "tasks.json").read_bytes()
    draft_bytes = (drafts / "tasks-with-draft-predictions.json").read_bytes()
    run_bytes = (drafts / "run.json").read_bytes()
    decision_bytes = decisions.read_bytes()
    manifest, tasks, predicted, run, review = map(json.loads, (manifest_bytes, tasks_bytes, draft_bytes, run_bytes, decision_bytes))
    if manifest.get("status") != "ready_for_annotation_not_training" or manifest.get("role") != "training_development":
        raise ValueError("Only completed training/development packages may be reviewed")
    if run.get("status") != "drafts_complete_not_ground_truth":
        raise ValueError("Expected a completed draft run")
    expected = {"package_manifest_sha256": digest(manifest_bytes), "tasks_sha256": digest(tasks_bytes), "predictions_sha256": digest(draft_bytes), "source_sha256": manifest["source_sha256"]}
    if any(run.get(key) != value for key, value in expected.items()) or manifest.get("tasks_sha256") != digest(tasks_bytes):
        raise ValueError("Draft run does not match the source package")
    if review.get("review_type") != "model_assisted_partial" or review.get("predictions_sha256") != digest(draft_bytes):
        raise ValueError("Decisions must identify these predictions and remain partial/model-assisted")
    records = manifest["frames"]
    if not records or len(tasks) != len(records) or len(predicted) != len(records):
        raise ValueError("Frame/task/draft counts differ")
    by_frame = {}
    for record, task, draft in zip(records, tasks, predicted):
        filename = record["filename"]
        if Path(filename).name != filename or filename in by_frame:
            raise ValueError("Unsafe or duplicate frame filename")
        validate_task_binding(task, record, manifest["game_id"], manifest["source_sha256"])
        if draft.get("data") != task["data"] or draft.get("annotations") or len(draft.get("predictions", [])) != 1:
            raise ValueError("Draft identity changed or contains annotations")
        frame = frames_root / manifest["game_id"] / filename
        if digest(frame.read_bytes()) != record["sha256"]:
            raise ValueError("Frame bytes differ from the prepared package")
        rectangles = draft["predictions"][0]["result"]
        validate_rectangles(rectangles)
        by_id = {}
        for rectangle in rectangles:
            rectangle_id = rectangle.get("id")
            if not isinstance(rectangle_id, str) or not rectangle_id or rectangle_id in by_id:
                raise ValueError("Missing or duplicate rectangle identity")
            if (rectangle.get("original_width"), rectangle.get("original_height")) != (record["width"], record["height"]):
                raise ValueError("Draft dimensions differ from the prepared frame")
            by_id[rectangle_id] = rectangle
        by_frame[filename] = (record, task, by_id)
    entries, seen = [], set()
    additions = review.get("additions", [])
    if not isinstance(additions, list):
        raise ValueError("Expected an additions list")
    if not isinstance(review.get("decisions"), list) or not (review["decisions"] or additions):
        raise ValueError("Expected at least one explicit decision")
    for decision in review["decisions"]:
        identity = (decision.get("filename"), decision.get("rectangle_id"))
        if identity in seen:
            raise ValueError("Duplicate decision")
        seen.add(identity)
        if identity[0] not in by_frame:
            raise ValueError("Decision references an unknown frame")
        record, task, rectangles = by_frame[identity[0]]
        if identity[1] not in rectangles or decision.get("decision") not in ("retain", "reject", "uncertain", "relabel", "resize"):
            raise ValueError("Unknown rectangle or decision")
        validate_edit(decision, rectangles[identity[1]])
        if not isinstance(decision.get("reason"), str) or not decision["reason"].strip():
            raise ValueError("Every decision needs an evidence reason")
        entries.append({**copy.deepcopy(decision), "frame_sha256": record["sha256"], "source_recording_second": record["recording_second"], "rectangle": copy.deepcopy(rectangles[identity[1]])})
    for addition in additions:
        identity = (addition.get("filename"), addition.get("rectangle_id"))
        if identity[0] not in by_frame or identity in seen:
            raise ValueError("Duplicate addition or unknown frame")
        record, task, rectangles = by_frame[identity[0]]
        if identity[1] in rectangles or addition.get("decision") != "add" or not isinstance(addition.get("reason"), str) or not addition["reason"].strip():
            raise ValueError("Addition needs a new identity and evidence reason")
        rectangle = added_rectangle(addition, record["width"], record["height"])
        seen.add(identity)
        entries.append({**copy.deepcopy(addition), "frame_sha256": record["sha256"], "source_recording_second": record["recording_second"], "rectangle": None, "added_rectangle": rectangle})
    return {"status": "partial_review_not_training_labels", "review_type": "model_assisted_partial", "role": "training_development", "human_completeness_review": False, "all_classes_reviewed": False, **expected, "run_sha256": digest(run_bytes), "decisions_sha256": digest(decision_bytes), "decisions": entries}


def corrected_drafts(drafts, ledger, package=None):
    raw = (Path(drafts) / "tasks-with-draft-predictions.json").read_bytes()
    if digest(raw) != ledger["predictions_sha256"]:
        raise ValueError("Cannot edit predictions different from the reviewed evidence")
    if ledger.get("status") != "partial_review_not_training_labels" or ledger.get("human_completeness_review") is not False or ledger.get("all_classes_reviewed") is not False:
        raise ValueError("Expected a partial model-assisted review ledger")
    tasks = json.loads(raw)
    addition_frames = {}
    if any(decision.get("decision") == "add" for decision in ledger["decisions"]):
        if package is None:
            raise ValueError("Additions require the original source package")
        manifest_bytes = (Path(package) / "manifest.json").read_bytes()
        run_bytes = (Path(drafts) / "run.json").read_bytes()
        run = json.loads(run_bytes)
        if digest(manifest_bytes) != ledger["package_manifest_sha256"] or digest(run_bytes) != ledger["run_sha256"] or run.get("package_manifest_sha256") != digest(manifest_bytes) or run.get("predictions_sha256") != digest(raw):
            raise ValueError("Addition source package differs from the original draft run")
        addition_frames = {record["filename"]: record for record in json.loads(manifest_bytes)["frames"]}
    by_frame = {}
    for task in tasks:
        filename = task["data"]["image"].rsplit("/", 1)[-1]
        if filename in by_frame or task.get("annotations") or len(task.get("predictions", [])) != 1:
            raise ValueError("Ambiguous or annotated draft tasks")
        by_frame[filename] = task
    rejected, uncertain, relabeled, resized, added, seen = {}, {}, {}, {}, {}, set()
    for decision in ledger["decisions"]:
        filename, rectangle_id = decision["filename"], decision["rectangle_id"]
        if (filename, rectangle_id) in seen or filename not in by_frame:
            raise ValueError("Duplicate decision or unknown frame")
        seen.add((filename, rectangle_id))
        task = by_frame[filename]
        if task["data"]["frame_sha256"] != decision["frame_sha256"] or task["data"]["source_recording_second"] != decision["source_recording_second"]:
            raise ValueError("Review decision frame binding changed")
        rectangles = [item for item in task["predictions"][0]["result"] if item["id"] == rectangle_id]
        if decision["decision"] == "add":
            proposed = decision.get("added_rectangle", {})
            record = addition_frames.get(filename)
            if record is None or record["sha256"] != decision["frame_sha256"] or record["recording_second"] != decision["source_recording_second"]:
                raise ValueError("Addition source frame metadata changed")
            rectangle = added_rectangle(decision, record["width"], record["height"])
            originals = task["predictions"][0]["result"]
            if rectangles or decision.get("rectangle") is not None or rectangle != proposed or any((item["original_width"], item["original_height"]) != (rectangle["original_width"], rectangle["original_height"]) for item in originals):
                raise ValueError("Added rectangle conflicts with original frame evidence")
            added.setdefault(filename, []).append(rectangle)
            continue
        if len(rectangles) != 1 or rectangles[0] != decision["rectangle"]:
            raise ValueError("Review decision rectangle binding changed")
        validate_edit(decision, rectangles[0])
        if decision["decision"] == "reject":
            rejected.setdefault(filename, set()).add(rectangle_id)
        elif decision["decision"] == "uncertain":
            uncertain.setdefault(filename, []).append(rectangle_id)
        elif decision["decision"] == "relabel":
            relabeled.setdefault(filename, {})[rectangle_id] = decision["target_label"]
        elif decision["decision"] == "resize":
            resized.setdefault(filename, {})[rectangle_id] = decision["bounds_pixels"]
        elif decision["decision"] != "retain":
            raise ValueError("Unknown review decision")
    ledger_hash = digest(json.dumps(ledger, sort_keys=True, allow_nan=False).encode())
    for filename, task in by_frame.items():
        prediction = task["predictions"][0]
        original_version = prediction.get("model_version")
        prediction["result"] = [item for item in prediction["result"] if item["id"] not in rejected.get(filename, set())]
        for rectangle in prediction["result"]:
            target = relabeled.get(filename, {}).get(rectangle["id"])
            if target is not None:
                rectangle["value"]["rectanglelabels"] = [target]
                rectangle.pop("score", None)
            bounds = resized.get(filename, {}).get(rectangle["id"])
            if bounds is not None:
                left, top, right, bottom = bounds
                width, height = rectangle["original_width"], rectangle["original_height"]
                rectangle["value"].update(x=left / width * 100, y=top / height * 100, width=(right - left) / width * 100, height=(bottom - top) / height * 100, rotation=0)
                rectangle.pop("score", None)
        prediction["result"].extend(copy.deepcopy(added.get(filename, [])))
        if relabeled.get(filename) or resized.get(filename) or added.get(filename):
            prediction.pop("score", None)
        prediction["model_version"] = "model-assisted-partial-" + ledger_hash[:12]
        task["review_provenance"] = {"status": "editable_draft_not_training_labels", "review_ledger_canonical_sha256": ledger_hash, "original_model_version": original_version, "rejected_ids": sorted(rejected.get(filename, set())), "uncertain_ids": sorted(uncertain.get(filename, [])), "human_completeness_review": False, "all_classes_reviewed": False}
        task["review_provenance"]["relabeled_ids"] = relabeled.get(filename, {})
        task["review_provenance"]["resized_ids"] = resized.get(filename, {})
        task["review_provenance"]["added_ids"] = [item["id"] for item in added.get(filename, [])]
    return tasks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("drafts", type=Path)
    parser.add_argument("decisions", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frames-root", type=Path, default=Path(__file__).resolve().parents[1] / "data" / "frames")
    parser.add_argument("--draft-output", type=Path, help="Optional separate editable predictions; never annotations")
    arguments = parser.parse_args()
    outputs = [arguments.output] + ([arguments.draft_output] if arguments.draft_output else [])
    if len({path.resolve() for path in outputs}) != len(outputs) or any(path.exists() or path.is_symlink() for path in outputs):
        raise FileExistsError("Review outputs must be distinct new paths")
    result = build_review(arguments.package, arguments.drafts, arguments.decisions, arguments.frames_root)
    edited = corrected_drafts(arguments.drafts, result, arguments.package) if arguments.draft_output else None
    with arguments.output.open("x") as stream:
        stream.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
    if edited is not None:
        with arguments.draft_output.open("x") as stream:
            stream.write(json.dumps(edited, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
