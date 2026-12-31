"""Prepare an isolated dataset snapshot; explicitly launch one bounded L4 experiment."""

import argparse
import hashlib
import importlib
import json
import math
from pathlib import Path
import shutil
import sys


ML = Path(__file__).resolve().parents[1]
EPOCHS = 2
BATCH = 4
TIMEOUT_SECONDS = 900
ROUNDING_TOLERANCE = 1e-9


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def prepare_snapshot(source, destination, validate):
    if destination.exists():
        raise ValueError("Snapshot destination already exists")
    shutil.copytree(source, destination)
    changes = []
    source_hashes = {}
    for split in ("train2017", "val2017"):
        relative = f"annotations/instances_{split}.json"
        original = source / relative
        source_hashes[relative] = sha256(original)
        document = json.loads(original.read_text())
        for annotation in document["annotations"]:
            box = annotation.get("bbox")
            if not isinstance(box, list) or len(box) != 4:
                continue
            for axis in (0, 1):
                coordinate = box[axis]
                if (type(coordinate) in (int, float) and math.isfinite(coordinate)
                        and -ROUNDING_TOLERANCE <= coordinate < 0):
                    changes.append({"split": split, "annotation_id": annotation["id"],
                                    "axis": axis, "before": coordinate, "after": 0.0})
                    box[axis] = 0.0
        (destination / relative).write_text(json.dumps(document))
    existing_manifest = destination / "manifest.json"
    if existing_manifest.exists():
        raise ValueError("This legacy-data normalization requires an unmanifested source")
    inventory = {str(path.relative_to(destination)): sha256(path)
                 for path in sorted(destination.rglob("*")) if path.is_file()}
    manifest = {"schema_version": 1, "files_sha256": inventory,
                "purpose": "bounded engineering smoke; not independent accuracy validation",
                "source_annotation_sha256": source_hashes, "roundoff_normalizations": changes,
                "historical_source_provenance": "unverified legacy inputs"}
    existing_manifest.write_text(json.dumps(manifest, indent=2))
    checked = validate(destination)
    for relative, expected in source_hashes.items():
        if sha256(source / relative) != expected:
            raise ValueError("Source annotations changed during snapshot preparation")
    return {"normalizations": changes, "source_annotation_sha256": source_hashes,
            "training_inputs": checked}


def load_trainer():
    sys.path.insert(0, str(ML))
    return importlib.import_module("train_modal")


def prepare_verified_snapshot(source, destination, validate):
    if destination.exists():
        raise ValueError("Snapshot destination already exists")
    if destination.resolve().is_relative_to(source.resolve()):
        raise ValueError("Snapshot destination must not be inside its source")
    original = validate(source)
    if original.get("manifest_sha256") is None:
        raise ValueError("Verified snapshots require a source manifest")
    shutil.copytree(source, destination)
    checked = validate(destination)
    if checked != original or validate(source) != original:
        raise ValueError("Manifested source changed during snapshot preparation")
    return {"normalizations": [], "source_manifest_sha256": original["manifest_sha256"],
            "training_inputs": checked}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--launch", action="store_true")
    parser.add_argument("--learning-rate-scale", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--dataset", type=Path,
                        help="Optional reviewed dataset; manifested inputs are copied without normalization")
    parser.add_argument("--init-checkpoint", type=Path,
                        help="Optional four-class AIM export to fine-tune; requires the ML environment")
    args = parser.parse_args()
    trainer = load_trainer()
    trainer.validate_run_name(args.name)
    trainer.validate_fine_tuning_options(args.learning_rate_scale, args.seed)
    initialization = (trainer.inspect_basketball_checkpoint(args.init_checkpoint)
                      if args.init_checkpoint is not None else None)
    root = ML / "data" / "experiments" / args.name
    root.mkdir(parents=True, exist_ok=False)
    source = args.dataset if args.dataset is not None else ML / "data" / "dataset"
    prepare = prepare_verified_snapshot if (source / "manifest.json").exists() else prepare_snapshot
    report = prepare(source, root / "dataset", trainer.validate_training_dataset)
    report["source_dataset"] = str(source.resolve())
    if initialization is not None:
        checkpoint_snapshot = root / "initialization.pth"
        shutil.copyfile(args.init_checkpoint, checkpoint_snapshot)
        if sha256(checkpoint_snapshot) != initialization["sha256"]:
            raise ValueError("Warm-start source changed during snapshot preparation")
        report["initialization"] = {**initialization, "mode": "basketball_warm_start",
                                    "snapshot": "initialization.pth", "optimizer_state": "not_resumed"}
    report.update({"name": args.name, "gpu": "L4", "epochs": EPOCHS, "batch": BATCH,
                   "timeout_seconds": TIMEOUT_SECONDS, "cpu": 2, "memory_mib": 8192,
                   "retries": 0, "status": "prepared", "paid_launch_requested": args.launch,
                   "fine_tuning": {"learning_rate_scale": args.learning_rate_scale, "seed": args.seed}})
    report_path = root / "experiment.json"
    report_path.write_text(json.dumps(report, indent=2))
    print(json.dumps({key: value for key, value in report.items() if key != "training_inputs"}, indent=2), flush=True)
    if not args.launch:
        return
    import modal
    remote = trainer.train.with_options(gpu="L4", cpu=(2, 2), memory=(8192, 8192),
                                        timeout=TIMEOUT_SECONDS, retries=0, max_containers=1)
    call = None
    report["status"] = "initializing"
    report_path.write_text(json.dumps(report, indent=2))
    try:
        with modal.enable_output(), trainer.app.run():
            directory = f"datasets/{args.name}"
            with trainer.volume.batch_upload(force=False) as upload:
                upload.put_directory(str(root / "dataset"), f"/{directory}")
                if initialization is not None:
                    if sha256(checkpoint_snapshot) != initialization["sha256"]:
                        raise ValueError("Warm-start snapshot changed before upload")
                    checkpoint_directory = f"initializations/{args.name}/{initialization['sha256']}.pth"
                    upload.put_file(str(checkpoint_snapshot), f"/{checkpoint_directory}")
                elif not any(entry.path.lstrip("/") == "yolox_m.pth" for entry in trainer.volume.listdir("/")):
                    upload.put_file(str(ML / "data" / "weights" / "yolox_m.pth"), "/yolox_m.pth")
            options = {}
            if args.learning_rate_scale != 1.0:
                options["learning_rate_scale"] = args.learning_rate_scale
            if args.seed is not None:
                options["seed"] = args.seed
            arguments = [args.name, EPOCHS, BATCH, directory]
            if initialization is not None:
                arguments.extend([checkpoint_directory, initialization["sha256"]])
            call = remote.spawn(*arguments, **options)
            report.update(status="running", call_id=call.object_id)
            report_path.write_text(json.dumps(report, indent=2))
            print(f"Started one bounded smoke call: {call.object_id}", flush=True)
            call.get(timeout=TIMEOUT_SECONDS + 120)
            trainer.fetch(args.name)
            report["status"] = "completed"
    except BaseException as error:
        report.update(status="failed_or_interrupted", error_type=type(error).__name__)
        if call is not None:
            try:
                call.cancel()
                report["cancellation_requested"] = True
            except Exception as cancel_error:
                report["cancellation_error_type"] = type(cancel_error).__name__
        raise
    finally:
        report_path.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
