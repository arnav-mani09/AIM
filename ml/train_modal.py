"""Fine-tune YOLOX-M on AIM's labeled frames using a GPU on Modal.

Run (after ml/tools/export_dataset.py):
    backend/.venv/bin/modal run ml/train_modal.py --name v1
    backend/.venv/bin/modal run ml/train_modal.py --name smoke --epochs 2   # quick check, a few cents
    backend/.venv/bin/modal run ml/train_modal.py --name v1 --fetch-only    # download a finished run
Add `--detach` after `modal run` to keep training going if the laptop disconnects.

What it does:
1. Uploads ml/data/dataset/ and the COCO yolox_m.pth start weights to a private Modal Volume.
2. Trains on train2017 and scores on val2017 (split by ml/games.yaml) every 10 epochs.
3. Runs the best checkpoint over val2017 and downloads, into ml/runs/<name>/ (gitignored):
     aim_yolox_m.pth         model weights only, for pre-labels and detection
     val_predictions.json    every box the model found on the test frames
     train_log.txt           the full training log
Then run ml/tools/detector_report.py for recall and precision per class.

This is its own app ("aim-train"), separate from the live aim-film app.
"""

import hashlib
import io
import json
import math
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import modal

app = modal.App("aim-train")
volume = modal.Volume.from_name("aim-train", create_if_missing=True)
VOL = Path("/vol")

YOLOX_COMMIT = "6ddff4824372906469a7fae2dc3206c7aa4bbaee"  # same YOLOX as ml/.venv
image = (
    modal.Image.debian_slim(python_version="3.10")
    .apt_install("git", "build-essential", "libgl1", "libglib2.0-0")
    .pip_install(
        "torch==2.4.1", "torchvision==0.19.1", "numpy<2", "opencv-python-headless==4.10.0.84",
        "loguru", "tqdm", "pycocotools", "tabulate", "psutil", "thop", "ninja", "tensorboard",
    )
    # --no-deps skips YOLOX's onnx pins, which only matter for exporting.
    .run_commands(f"pip install --no-deps --no-build-isolation git+https://github.com/Megvii-BaseDetection/YOLOX.git@{YOLOX_COMMIT}")
)

ML = Path(__file__).resolve().parent
INPUT_SIZE = 960  # the ball is a few pixels wide on sideline film; 640 loses it
CLASS_NAMES = ("ball", "player", "referee", "rim")
MAX_METADATA_BYTES = 64 * 1024 * 1024
MAX_FILE_BYTES = 512 * 1024 * 1024
MAX_DATASET_BYTES = 128 * 1024 * 1024 * 1024
MAX_RECORDS = 100_000


def validate_run_name(name: str) -> None:
    if not isinstance(name, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}", name) is None:
        raise ValueError("Run name must be 1-100 ASCII letters, digits, dots, underscores or hyphens, starting with a letter or digit")


def validate_launch_arguments(name: str, epochs: int, batch: int) -> None:
    validate_run_name(name)
    for field, value in (("epochs", epochs), ("batch", batch)):
        if type(value) is not int or value <= 0:
            raise ValueError(f"{field} must be a positive integer")


def validate_fine_tuning_options(learning_rate_scale=1.0, seed=None):
    if (type(learning_rate_scale) not in (int, float)
            or not math.isfinite(learning_rate_scale) or not 0 < learning_rate_scale <= 1):
        raise ValueError("Learning-rate scale must be finite and in (0, 1]")
    if seed is not None and (type(seed) is not int or not 0 <= seed < 2**32):
        raise ValueError("Seed must be an integer in [0, 2**32)")


def validate_initialization_reference(name, checkpoint, digest):
    if checkpoint is None and digest is None:
        return
    if (not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or checkpoint != f"initializations/{name}/{digest}.pth"):
        raise ValueError("Warm-start checkpoint must be run-scoped and bound to its SHA-256")


def inspect_basketball_checkpoint(path: Path) -> dict:
    """Inspect an AIM export on CPU, without unsafe pickle loading or inference."""
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_FILE_BYTES:
        raise ValueError("Warm-start checkpoint is empty, not a file or exceeds the byte limit")
    import torch
    from yolox.exp import get_exp

    with path.open("rb") as stream:
        content = stream.read(MAX_FILE_BYTES + 1)
    if not content or len(content) > MAX_FILE_BYTES:
        raise ValueError("Warm-start checkpoint is empty or exceeds the byte limit")
    checkpoint = torch.load(io.BytesIO(content), map_location="cpu", weights_only=True)
    if (not isinstance(checkpoint, dict) or type(checkpoint.get("num_classes")) is not int
            or checkpoint["num_classes"] != len(CLASS_NAMES)
            or type(checkpoint.get("input_size")) is not int or checkpoint["input_size"] != INPUT_SIZE
            or not isinstance(checkpoint.get("model"), dict)):
        raise ValueError("Warm-start requires a four-class, 960-input AIM model export")
    with torch.random.fork_rng(devices=[]):
        experiment = get_exp(None, "yolox-m")
        experiment.num_classes = len(CLASS_NAMES)
        expected = experiment.get_model().state_dict()
    actual = checkpoint["model"]
    if set(actual) != set(expected):
        raise ValueError("Warm-start state keys do not match the basketball YOLOX-M architecture")
    for key, template in expected.items():
        value = actual[key]
        if (not isinstance(value, torch.Tensor) or value.shape != template.shape
                or value.dtype != template.dtype or not torch.isfinite(value).all().item()):
            raise ValueError("Warm-start tensor shape, dtype or finite-value check failed")
    return {"sha256": hashlib.sha256(content).hexdigest(), "size_bytes": len(content),
            "num_classes": len(CLASS_NAMES), "input_size": INPUT_SIZE,
            "architecture": "yolox-m", "state_tensors": len(actual),
            "validation": "exact_architecture_and_finite_weights",
            "historical_label_provenance": "not_established_by_checkpoint_inspection"}


def validate_training_dataset(dataset: Path) -> dict:
    """Check consumed COCO inputs and, when present, the exporter's hash inventory."""
    dataset = dataset.resolve(strict=True)
    remaining = MAX_DATASET_BYTES
    hashes = {}

    def checked_path(relative):
        if (not isinstance(relative, str) or not relative or "\\" in relative
                or Path(relative).is_absolute() or ".." in Path(relative).parts):
            raise ValueError(f"Unsafe dataset path: {relative!r}")
        path = dataset / relative
        if not path.resolve(strict=True).is_relative_to(dataset) or not path.is_file():
            raise ValueError(f"Dataset file escapes root or is not a file: {relative}")
        return path

    def fingerprint(relative):
        nonlocal remaining
        if relative in hashes:
            return hashes[relative]
        path = checked_path(relative)
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError(f"Dataset file exceeds size limit: {relative}")
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                size += len(chunk)
                remaining -= len(chunk)
                if size > MAX_FILE_BYTES or remaining < 0:
                    raise ValueError("Dataset exceeds validation byte budget")
                digest.update(chunk)
        hashes[relative] = digest.hexdigest()
        return hashes[relative]

    def metadata(relative):
        path = checked_path(relative)
        with path.open("rb") as stream:
            content = stream.read(MAX_METADATA_BYTES + 1)
        if len(content) > MAX_METADATA_BYTES:
            raise ValueError(f"Dataset metadata exceeds size limit: {relative}")
        def unique_keys(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise ValueError(f"Duplicate JSON key: {key}")
                result[key] = value
            return result
        document = json.loads(content, object_pairs_hook=unique_keys)
        if not isinstance(document, dict):
            raise ValueError(f"Expected JSON object: {relative}")
        hashes[relative] = hashlib.sha256(content).hexdigest()
        return document

    consumed = set()
    split_hashes = set()
    counts = {}
    for split in ("train2017", "val2017"):
        annotation_path = f"annotations/instances_{split}.json"
        coco = metadata(annotation_path)
        categories = coco.get("categories")
        if (not isinstance(categories, list) or len(categories) != len(CLASS_NAMES)
                or any(not isinstance(category, dict) or type(category.get("id")) is not int
                       for category in categories)
                or sorted((category["id"], category.get("name")) for category in categories)
                != list(enumerate(CLASS_NAMES))):
            raise ValueError(f"{split}: expected class IDs 0:ball, 1:player, 2:referee, 3:rim")
        images, annotations = coco.get("images"), coco.get("annotations")
        if (not isinstance(images, list) or not images or len(images) > MAX_RECORDS
                or not isinstance(annotations, list) or len(annotations) > MAX_RECORDS):
            raise ValueError(f"{split}: empty, missing or oversized COCO records")
        image_by_id, filenames, current_hashes = {}, set(), set()
        for record in images:
            if (not isinstance(record, dict) or type(record.get("id")) is not int
                    or record["id"] in image_by_id
                    or any(type(record.get(axis)) is not int or record[axis] <= 0
                           for axis in ("width", "height"))):
                raise ValueError(f"{split}: invalid or duplicate image record")
            filename = record.get("file_name")
            if not isinstance(filename, str) or Path(filename).name != filename or filename in filenames:
                raise ValueError(f"{split}: unsafe or duplicate image filename")
            relative = f"{split}/{filename}"
            current_hashes.add(fingerprint(relative))
            consumed.add(relative)
            filenames.add(filename)
            image_by_id[record["id"]] = record
        if current_hashes & split_hashes:
            raise ValueError("Identical image bytes cross train/validation splits")
        split_hashes.update(current_hashes)
        annotation_ids = set()
        for record in annotations:
            if (not isinstance(record, dict) or type(record.get("id")) is not int
                    or record["id"] in annotation_ids
                    or type(record.get("image_id")) is not int or record["image_id"] not in image_by_id
                    or type(record.get("category_id")) is not int
                    or record["category_id"] not in range(len(CLASS_NAMES))):
                raise ValueError(f"{split}: invalid annotation ID, image reference or category")
            box = record.get("bbox")
            image_record = image_by_id[record["image_id"]]
            if (not isinstance(box, list) or len(box) != 4
                    or any(type(value) not in (int, float) or not math.isfinite(value) for value in box)
                    or box[0] < 0 or box[1] < 0 or box[2] <= 0 or box[3] <= 0
                    or box[0] + box[2] > image_record["width"] + 1e-6
                    or box[1] + box[3] > image_record["height"] + 1e-6):
                raise ValueError(f"{split}: invalid bounding box")
            annotation_ids.add(record["id"])
        consumed.add(annotation_path)
        counts[split] = {"images": len(images), "annotations": len(annotations)}

    manifest_hash = None
    if (dataset / "manifest.json").exists() or (dataset / "manifest.json").is_symlink():
        manifest = metadata("manifest.json")
        inventory = manifest.get("files_sha256")
        if (type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1
                or not isinstance(inventory, dict) or len(inventory) > MAX_RECORDS
                or not consumed.issubset(inventory) or "manifest.json" in inventory):
            raise ValueError("Invalid or incomplete dataset manifest inventory")
        for relative, expected in inventory.items():
            if (not isinstance(expected, str) or len(expected) != 64
                    or any(character not in "0123456789abcdef" for character in expected)
                    or fingerprint(relative) != expected):
                raise ValueError(f"Dataset manifest hash mismatch: {relative}")
        manifest_hash = hashes["manifest.json"]
    return {"classes": list(CLASS_NAMES), "counts": counts,
            "manifest_sha256": manifest_hash,
            "provenance_status": "verified_inventory" if manifest_hash else "legacy_unmanifested",
            "consumed_files_sha256": {relative: hashes[relative] for relative in sorted(consumed)}}

EXP_TEMPLATE = '''
import os
import torch.multiprocessing
from yolox.exp import Exp as BaseExp

# Containers block passing tensors between data workers by file descriptor; use files instead.
torch.multiprocessing.set_sharing_strategy("file_system")

class Exp(BaseExp):
    def __init__(self):
        super().__init__()
        self.depth, self.width = 0.67, 0.75  # YOLOX-M
        self.num_classes = 4  # ball, player, referee, rim (ml/classes.yaml)
        self.exp_name = "{name}"
        self.output_dir = "{runs}"
        self.data_dir = "{data}"
        self.train_ann = "instances_train2017.json"
        self.val_ann = "instances_val2017.json"
        self.input_size = self.test_size = ({size}, {size})
        self.max_epoch = {epochs}
        self.no_aug_epochs = min(15, max(1, {epochs} // 6))
        self.warmup_epochs = min(3, max(1, {epochs} // 10))
        self.eval_interval = min(10, {epochs})
        self.save_history_ckpt = False  # keep only best and latest
        self.data_num_workers = 4
        # Small dataset: keep augmentation, but milder scaling so the ball isn't shrunk away.
        self.mosaic_scale = (0.5, 1.5)
        self.mixup_prob = 0.5
        self.degrees = 5.0
'''


def training_experiment(name, runs, data, size, epochs, learning_rate_scale=1.0, seed=None):
    validate_fine_tuning_options(learning_rate_scale, seed)
    source = EXP_TEMPLATE.format(name=name, runs=runs, data=data, size=size, epochs=epochs)
    if learning_rate_scale != 1.0:
        source += f"        self.basic_lr_per_img *= {learning_rate_scale!r}\n"
    if seed is not None:
        source += f"        self.seed = {seed!r}\n"
    return source


# Any of these works; Modal takes whichever is free first (L4 is cheapest).
@app.function(image=image, gpu=["L4", "A10G", "L40S"], volumes={VOL: volume}, timeout=3 * 60 * 60)
def train(name: str, epochs: int, batch: int, dataset_directory: str = "dataset",
          initialization_checkpoint: str | None = None,
          initialization_sha256: str | None = None,
          learning_rate_scale: float = 1.0, seed: int | None = None) -> dict:
    validate_launch_arguments(name, epochs, batch)
    validate_fine_tuning_options(learning_rate_scale, seed)
    validate_initialization_reference(name, initialization_checkpoint, initialization_sha256)
    if dataset_directory != "dataset":
        if not isinstance(dataset_directory, str) or not dataset_directory.startswith("datasets/"):
            raise ValueError("Invalid training dataset directory")
        validate_run_name(dataset_directory[len("datasets/"):])
    import shutil
    import sys

    runs = VOL / "runs"
    with TemporaryDirectory(prefix="aim-dataset-") as directory:
        data = Path(directory) / "dataset"
        shutil.copytree(VOL / dataset_directory, data)
        training_inputs = validate_training_dataset(data)
        initialization = {"mode": "coco_pretrained", "volume_path": "yolox_m.pth",
                          "validation": "legacy_initialization_not_hash_bound"}
        checkpoint_path = VOL / "yolox_m.pth"
        if initialization_checkpoint is not None:
            source = VOL / initialization_checkpoint
            if not source.resolve(strict=True).is_relative_to(VOL.resolve(strict=True)):
                raise ValueError("Warm-start checkpoint escapes the training volume")
            if not source.is_file() or not 0 < source.stat().st_size <= MAX_FILE_BYTES:
                raise ValueError("Warm-start checkpoint is empty, not a file or exceeds the byte limit")
            checkpoint_path = Path(directory) / "initialization.pth"
            shutil.copyfile(source, checkpoint_path)
            initialization = inspect_basketball_checkpoint(checkpoint_path)
            if initialization["sha256"] != initialization_sha256:
                raise ValueError("Warm-start checkpoint hash mismatch")
            initialization.update(mode="basketball_warm_start", volume_path=initialization_checkpoint,
                                  optimizer_state="not_resumed")
        out = runs / name
        if out.exists():
            shutil.rmtree(out)  # a rerun with the same name starts fresh
        exp_file = Path("/tmp/aim_exp.py")
        experiment_source = training_experiment(name, runs, data, INPUT_SIZE, epochs,
                                                learning_rate_scale, seed)
        exp_file.write_text(experiment_source)

        log = []
        cmd = [sys.executable, "-m", "yolox.tools.train", "-f", str(exp_file), "-d", "1", "-b", str(batch),
               "--fp16", "-c", str(checkpoint_path)]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in proc.stdout:
            print(line, end="")
            log.append(line)
        # YOLOX catches its own errors and still exits 0, so check that a model was saved.
        if proc.wait() != 0 or not (out / "best_ckpt.pth").exists():
            raise RuntimeError("training failed; see the log above")

        best = predict_val(out / "best_ckpt.pth", data)
        # Everything the laptop needs goes in the volume, so a dropped connection loses nothing.
        (out / "train_log.txt").write_text("".join(log))
        (out / "val_predictions.json").write_text(json.dumps(best["predictions"], default=float))
        (out / "summary.json").write_text(json.dumps(
            {"best_ap": best["best_ap"], "training_inputs": training_inputs,
             "initialization": initialization,
             "fine_tuning": {"learning_rate_scale": learning_rate_scale, "seed": seed,
                             "experiment_sha256": hashlib.sha256(experiment_source.encode()).hexdigest()}},
            default=float))
        volume.commit()


def predict_val(ckpt: Path, data: Path) -> dict:
    """Run the best checkpoint over every test frame and keep weights-only for download."""
    import cv2
    import torch
    from yolox.data.data_augment import ValTransform
    from yolox.utils import postprocess

    from yolox.exp import get_exp

    exp = get_exp("/tmp/aim_exp.py")
    model = exp.get_model()
    state = torch.load(ckpt, map_location="cpu", weights_only=False)
    best_ap = state.get("best_ap")
    if (isinstance(best_ap, bool) or not isinstance(best_ap, (int, float))
            or not math.isfinite(best_ap) or not 0 <= best_ap <= 1):
        raise ValueError("Training checkpoint best_ap must be a finite number between zero and one")
    model.load_state_dict(state["model"])
    model = model.cuda().eval()
    weights = ckpt.parent / "aim_yolox_m.pth"

    coco = json.loads((data / "annotations" / "instances_val2017.json").read_text())
    transform, preds = ValTransform(legacy=False), []
    for im in coco["images"]:
        img = cv2.imread(str(data / "val2017" / im["file_name"]))
        if (img is None or len(img.shape) != 3 or img.shape[2] != 3
                or img.shape[:2] != (im["height"], im["width"])):
            raise ValueError(f"Validation image cannot be decoded with its annotated dimensions: {im['id']}")
        ratio = min(INPUT_SIZE / img.shape[0], INPUT_SIZE / img.shape[1])
        tensor, _ = transform(img, None, (INPUT_SIZE, INPUT_SIZE))
        with torch.no_grad():
            outputs = postprocess(model(torch.from_numpy(tensor).unsqueeze(0).float().cuda()),
                                  exp.num_classes, conf_thre=0.05, nms_thre=0.45)
        if not isinstance(outputs, (list, tuple)) or len(outputs) != 1:
            raise ValueError("Validation detector must return exactly one result per image")
        out = outputs[0]
        rows = [] if out is None else out.cpu().tolist()
        if not isinstance(rows, (list, tuple)):
            raise ValueError("Validation detector rows must be a sequence")
        for row in rows:
            if (not isinstance(row, (list, tuple)) or len(row) != 7
                    or any(isinstance(value, bool) or not isinstance(value, (int, float))
                           or not math.isfinite(value) for value in row)):
                raise ValueError("Validation detector rows must contain seven finite numbers")
            x0, y0, x1, y1, obj, cls_conf, cls = row
            if (x1 <= x0 or y1 <= y0 or not 0 <= obj <= 1 or not 0 <= cls_conf <= 1
                    or cls != int(cls) or not 0 <= cls < exp.num_classes):
                raise ValueError("Validation detector geometry, confidence or class is invalid")
            x0, y0, x1, y1 = (v / ratio for v in (x0, y0, x1, y1))
            box = [x0, y0, x1 - x0, y1 - y0]
            if not all(math.isfinite(value) for value in box):
                raise ValueError("Validation detector projected geometry is nonfinite")
            preds.append({"image_id": im["id"], "category_id": int(cls), "score": obj * cls_conf,
                          "bbox": box})
    torch.save({"model": state["model"], "num_classes": exp.num_classes, "input_size": INPUT_SIZE}, weights)
    return {"predictions": preds, "best_ap": float(best_ap)}


@app.local_entrypoint()
def main(name: str = "v1", epochs: int = 100, batch: int = 8, fetch_only: bool = False):
    validate_run_name(name)
    if fetch_only:  # the run finished but the laptop lost the connection
        return fetch(name)
    validate_launch_arguments(name, epochs, batch)
    dataset = ML / "data" / "dataset"
    if not (dataset / "annotations" / "instances_train2017.json").exists():
        raise SystemExit("No dataset yet. Run: ml/.venv-labelstudio/bin/python ml/tools/export_dataset.py")
    validate_training_dataset(dataset)

    # Replace the dataset in the volume so frames from an older export don't linger.
    try:
        volume.remove_file("dataset", recursive=True)
    except Exception:
        pass
    have_weights = any(e.path == "yolox_m.pth" for e in volume.listdir("/"))
    with volume.batch_upload(force=True) as upload:
        upload.put_directory(str(dataset), "/dataset")
        if not have_weights:
            upload.put_file(str(ML / "data" / "weights" / "yolox_m.pth"), "/yolox_m.pth")
    print(f"uploaded dataset; training {name} for {epochs} epochs", flush=True)

    # spawn() runs on Modal on its own; a blocking .remote() call gets cancelled when the
    # laptop's connection drops, even with --detach. Wait for it, reconnecting after drops.
    call = train.spawn(name, epochs, batch)
    print(f"started {call.object_id}", flush=True)
    import time
    from grpclib.exceptions import StreamTerminatedError

    drops = 0
    while True:
        try:
            call.get(timeout=60)
            break
        except (TimeoutError, modal.exception.TimeoutError):
            continue
        except (modal.exception.ConnectionError, StreamTerminatedError, OSError) as exc:
            drops += 1
            if drops > 30:
                raise SystemExit(f"lost Modal {drops} times; finish later with --fetch-only ({exc})")
            print(f"connection dropped ({exc}); reconnecting", flush=True)
            time.sleep(30)
            call = modal.FunctionCall.from_id(call.object_id)
    fetch(name)


def fetch(name: str) -> None:
    """Download a finished run from the volume into ml/runs/<name>/."""
    validate_run_name(name)
    out = ML / "runs" / name
    out.mkdir(parents=True, exist_ok=True)
    files = ("aim_yolox_m.pth", "val_predictions.json", "train_log.txt", "summary.json")
    with TemporaryDirectory(prefix=".fetch-", dir=out.parent) as temporary:
        staging = Path(temporary)
        for file in files:
            with open(staging / file, "wb") as destination:
                for chunk in volume.read_file(f"runs/{name}/{file}"):
                    destination.write(chunk)
        best_ap = json.loads((staging / "summary.json").read_text())["best_ap"]
        for file in files:
            (staging / file).replace(out / file)
    print(f"best COCO AP (0.5:0.95) on the test frames: {best_ap}")
    print(f"saved to {out}. Next: ml/.venv/bin/python ml/tools/detector_report.py {name}")
