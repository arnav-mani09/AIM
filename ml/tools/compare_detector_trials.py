"""Compare complete, source-bound detector evaluations without promoting weights."""

import argparse
import json
from pathlib import Path

from local_detector_baseline import CATEGORIES, digest, evaluate, verify_manifest, write_new


def read_json(path):
    return json.loads(path.read_bytes())


def checked_evaluation(folder):
    manifest = read_json(folder / "manifest.json")
    result = read_json(folder / "result.json")
    if (result["status"] != "complete" or result["failure"] is not None
            or result["provenance_verified_after"] is not True
            or result["manifest_sha256"] != digest(folder / "manifest.json")):
        raise ValueError("Evaluation is incomplete or has invalid provenance")
    verify_manifest(manifest)
    annotations = read_json(folder / "annotations.json")
    if digest(folder / "annotations.json") != manifest["annotations"]["sha256"]:
        raise ValueError("Evaluation annotation snapshot differs from its source")
    recomputed, _ = evaluate(annotations, read_json(folder / "predictions.json"),
                             result["coverage"]["processed_image_ids"])
    if (not recomputed["coverage"]["complete"] or recomputed["coverage"] != result["coverage"]
            or recomputed["metrics"] != result["metrics"]):
        raise ValueError("Saved metrics or coverage differ from recomputed predictions")
    excluded = {manifest["checkpoint"]["path"], str((folder / "annotations.json").resolve())}
    sources = {record["path"]: record for record in manifest["files"] if record["path"] not in excluded}
    return manifest, result, annotations, sources


def compare_trials(baseline, candidate, training_run):
    baseline_manifest, before, annotations, baseline_sources = checked_evaluation(baseline)
    candidate_manifest, after, _, candidate_sources = checked_evaluation(candidate)
    for field in ("annotations", "images", "protocol", "dependencies", "runtime", "categories"):
        if baseline_manifest[field] != candidate_manifest[field]:
            raise ValueError(f"Paired evaluation differs in {field}")
    if (baseline_sources != candidate_sources
            or before["coverage"]["processed_image_ids"] != after["coverage"]["processed_image_ids"]):
        raise ValueError("Paired evaluation differs in source inventory or processed image order")
    summary = read_json(training_run / "summary.json")
    if (summary["initialization"]["mode"] != "basketball_warm_start"
            or summary["initialization"]["sha256"] != baseline_manifest["checkpoint"]["sha256"]
            or digest(training_run / "aim_yolox_m.pth") != candidate_manifest["checkpoint"]["sha256"]
            or summary["training_inputs"]["consumed_files_sha256"]["annotations/instances_val2017.json"]
            != candidate_manifest["annotations"]["sha256"]):
        raise ValueError("Training inputs or checkpoints do not bind to the paired evaluation")
    classes = {}
    for name in CATEGORIES.values():
        previous, current = before["metrics"][name], after["metrics"][name]
        if previous["cutoff"] != current["cutoff"] or previous["labels"] != current["labels"]:
            raise ValueError("Class cutoff or label denominator differs")
        deltas = {f"{field}_delta": current[field] - previous[field]
                  for field in ("matched", "missed_annotations", "unmatched_predictions")}
        classes[name] = {"baseline": previous, "candidate": current, **deltas}
    return {
        "status": "paired_cpu_fixed_cutoff_development_comparison",
        "validation_images": len(annotations["images"]),
        "validation_annotations": len(annotations["annotations"]),
        "classes": classes, "candidate_training_best_ap": summary["best_ap"],
        "fine_tuning": summary.get("fine_tuning"),
        "baseline_checkpoint_sha256": baseline_manifest["checkpoint"]["sha256"],
        "candidate_checkpoint_sha256": candidate_manifest["checkpoint"]["sha256"],
        "protocol": baseline_manifest["protocol"], "production_promoted": False,
        "evidence": {str(path.resolve()): digest(path) for path in (
            baseline / "result.json", baseline / "predictions.json", baseline / "manifest.json",
            candidate / "result.json", candidate / "predictions.json", candidate / "manifest.json",
            training_run / "summary.json", Path(__file__))},
        "limitations": [
            "Reused development labels may be incomplete; this is not an untouched holdout.",
            "Unmatched predictions are not necessarily false objects; visual adjudication is required.",
            "CPU detector agreement is not GPU deployment, identity, event or box-score accuracy.",
            "Equal aggregate matches can hide different individual missed labels.",
            "No automatic promotion decision is made."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("baseline", "candidate", "training-run", "output"):
        parser.add_argument(f"--{argument}", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Comparison output already exists")
    report = compare_trials(args.baseline, args.candidate, args.training_run)
    write_new(args.output, report)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
