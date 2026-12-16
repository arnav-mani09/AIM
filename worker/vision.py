"""Player detection and tracking for a whole game, used by film_worker.detect_players.

Reads frames at 10 fps from ffmpeg, runs the AIM YOLOX detector on the GPU in batches,
links player boxes into tracks with ByteTrack, and keeps each track's jersey color so
the backend can name the two teams once it knows their colors.
"""

import math
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import cv2
import numpy as np
import supervision as sv
import torch
import torch.nn.functional as F

CLASSES = {0: "ball", 1: "player", 2: "referee", 3: "rim"}
PLAYER = 1
MAX_HEIGHT = 1080  # the detector was trained on 1080p frames
PAD_VALUE = 114.0  # YOLOX pads with gray
DECODER_EXIT_TIMEOUT = 5


def load_model(weights: Path, device: str = "cuda"):
    state = torch.load(weights, map_location="cpu", weights_only=True)
    if not isinstance(state, Mapping):
        raise ValueError("Detector checkpoint must contain model weights and metadata")
    if type(state.get("num_classes")) is not int or state["num_classes"] != len(CLASSES):
        raise ValueError("Detector checkpoint must have exactly four AIM classes")
    if type(state.get("input_size")) is not int or state["input_size"] <= 0:
        raise ValueError("Detector checkpoint input_size must be a positive integer")
    parameters = state.get("model")
    if not isinstance(parameters, Mapping) or not parameters or any(
        not isinstance(key, str) or not isinstance(value, torch.Tensor)
        for key, value in parameters.items()
    ):
        raise ValueError("Detector checkpoint model must be a nonempty tensor state dictionary")
    if any(not torch.isfinite(value).all().item() for value in parameters.values()):
        raise ValueError("Detector checkpoint model contains nonfinite weights")

    from yolox.exp import get_exp
    exp = get_exp(None, "yolox-m")
    exp.num_classes = state["num_classes"]
    model = exp.get_model()
    model.load_state_dict(state["model"])
    model = model.to(device).eval()
    if device == "cuda":
        model = model.half()
    return model, exp.num_classes, state["input_size"]


def output_size(width: int, height: int) -> tuple[int, int]:
    """Frame size the detector sees: at most MAX_HEIGHT tall, even width. Boxes use it."""
    if any(type(value) is not int or value <= 0 for value in (width, height)):
        raise ValueError("Video dimensions must be positive integers")
    out_h = min(height, MAX_HEIGHT)
    out_w = round(width * out_h / height / 2) * 2
    if out_w <= 0:
        raise ValueError("Video dimensions produce an empty detector raster")
    return out_w, out_h


def _close_decoder(proc, stop: bool) -> int:
    cleanup_error = None
    try:
        proc.stdout.close()
    except Exception as exc:
        cleanup_error = exc
    if stop:
        try:
            if proc.poll() is None:
                proc.terminate()
        except ProcessLookupError:
            pass
        except Exception as exc:
            cleanup_error = cleanup_error or exc
    try:
        returncode = proc.wait(timeout=DECODER_EXIT_TIMEOUT)
    except subprocess.TimeoutExpired:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        except Exception as exc:
            cleanup_error = cleanup_error or exc
        try:
            proc.wait(timeout=DECODER_EXIT_TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Video decoder did not exit after forced shutdown") from exc
        raise RuntimeError("Video decoder shutdown timed out") from cleanup_error
    if cleanup_error is not None:
        raise cleanup_error
    return returncode


def read_frames(path: Path, fps: int, width: int, height: int):
    """Yield (seconds, BGR frame) at `fps`, scaled to output_size()."""
    if type(fps) is not int or fps <= 0:
        raise ValueError("Sampling rate must be a positive integer")
    out_w, out_h = output_size(width, height)
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-vf", f"fps={fps},scale={out_w}:{out_h}",
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=out_w * out_h * 3 * 4)
    size, index = out_w * out_h * 3, 0
    exhausted = False
    try:
        while True:
            buffer = bytearray()
            while len(buffer) < size:
                chunk = proc.stdout.read(size - len(buffer))
                if not chunk:
                    break
                buffer.extend(chunk)
            if not buffer:
                exhausted = True
                break
            if len(buffer) != size:
                raise RuntimeError("Video decoder returned an incomplete frame")
            yield index / fps, np.frombuffer(buffer, np.uint8).reshape(out_h, out_w, 3)
            index += 1
    finally:
        had_error = sys.exc_info()[0] is not None
        try:
            returncode = _close_decoder(proc, stop=not exhausted)
        except Exception:
            if not had_error:
                raise
    if returncode != 0:
        raise RuntimeError("Video decoder failed")
    if index == 0:
        raise RuntimeError("Video decoder returned no frames")


def preprocess(frames: list, size: int, device: str):
    """Resize and pad a batch on the GPU the way YOLOX's ValTransform does on the CPU."""
    h, w = frames[0].shape[:2]
    ratio = min(size / h, size / w)
    batch = torch.from_numpy(np.stack(frames)).to(device).permute(0, 3, 1, 2).float()
    batch = F.interpolate(batch, size=(int(h * ratio), int(w * ratio)), mode="bilinear", align_corners=False)
    padded = torch.full((len(frames), 3, size, size), PAD_VALUE, device=device)
    padded[:, :, : batch.shape[2], : batch.shape[3]] = batch
    return (padded.half() if device == "cuda" else padded), ratio


def torso_lab(image, box):
    """Median Lab color of the jersey area: middle half across, 20-50% down the box."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    image_h, image_w = image.shape[:2]
    left, right = (min(image_w, max(0, int(value))) for value in (x0 + 0.25 * w, x1 - 0.25 * w))
    top, bottom = (min(image_h, max(0, int(value))) for value in (y0 + 0.2 * h, y0 + 0.5 * h))
    crop = image[top:bottom, left:right]
    if crop.size == 0:
        return None
    return np.median(cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).reshape(-1, 3), axis=0)


def box_coordinates(box):
    """Compact coordinates without collapsing a positive-width or positive-height box."""
    original = [float(value) for value in box]
    rounded = [round(value, 1) for value in original]
    return rounded if rounded[2] > rounded[0] and rounded[3] > rounded[1] else original


def color_groups(colors: dict, min_samples: int = 5) -> dict:
    """Split tracks into two jersey-color groups (0 and 1), or "unsure" near the middle.
    Gym light shifts brightness much more than hue, so brightness counts for half."""
    feature = lambda lab: np.array([0.5 * lab[0], lab[1], lab[2]], dtype=np.float32)
    meds = {tid: np.median(labs, axis=0) for tid, labs in colors.items()}
    steady = [tid for tid, labs in colors.items() if len(labs) >= min_samples]
    if len(steady) < 2:
        return {"centers_lab": [], "track_group": {str(t): "unsure" for t in meds}}
    data = np.stack([feature(meds[t]) for t in steady])
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 0.5)
    _, _, centers = cv2.kmeans(data, 2, None, criteria, 10, cv2.KMEANS_PP_CENTERS)
    gap = float(np.linalg.norm(centers[0] - centers[1]))
    if gap == 0:
        return {"centers_lab": [], "track_group": {str(t): "unsure" for t in meds}}
    groups = {}
    for tid, med in meds.items():
        d = [float(np.linalg.norm(feature(med) - c)) for c in centers]
        best = int(np.argmin(d))
        groups[str(tid)] = best if d[1 - best] - d[best] >= 0.25 * gap else "unsure"
    # Centers back in plain Lab (brightness un-halved) so they can be compared to jersey colors.
    return {"centers_lab": [[float(c[0] * 2), float(c[1]), float(c[2])] for c in centers], "track_group": groups}


def detect_and_track(path: Path, info: dict, weights: Path, model_version: str, fps: int = 10,
                     batch_size: int = 16, cutoffs: dict | None = None, new_track_score: float = 0.5,
                     device: str = "cuda", log=print) -> dict:
    """Run the detector over the whole game. Returns the tracks document (see film_worker).

    Player boxes down to cutoffs["player"] go to ByteTrack, which uses the weak ones only to
    keep existing tracks alive; a new track needs a box scoring new_track_score or more."""
    if type(fps) is not int or fps <= 0:
        raise ValueError("Sampling rate must be a positive integer")
    if type(batch_size) is not int or batch_size <= 0:
        raise ValueError("Detector batch size must be a positive integer")
    output_size(info["width"], info["height"])
    if cutoffs is None:
        cutoffs = {"ball": 0.2, "player": 0.1, "referee": 0.35, "rim": 0.5}
    if not isinstance(cutoffs, Mapping) or set(cutoffs) != set(CLASSES.values()):
        raise ValueError("Detector cutoffs must specify exactly the four AIM classes")
    for value in (*cutoffs.values(), new_track_score):
        if (not isinstance(value, (int, float)) or isinstance(value, bool)
                or not 0 <= value <= 1 or not math.isfinite(value)):
            raise ValueError("Detector thresholds must be finite probabilities")
    cutoffs = dict(cutoffs)
    from yolox.utils import postprocess

    model, num_classes, size = load_model(weights, device)
    tracker = sv.ByteTrack(track_activation_threshold=new_track_score, frame_rate=fps, lost_track_buffer=3 * fps)
    frames_out, colors, spans = [], {}, {}
    pending: list = []
    min_cut = min(cutoffs.values())

    def flush():
        images = [img for _, img in pending]
        tensor, ratio = preprocess(images, size, device)
        with torch.no_grad():
            predictions = model(tensor)
            if (not isinstance(predictions, torch.Tensor) or not torch.is_floating_point(predictions)
                    or predictions.ndim != 3 or predictions.shape[0] != len(pending)
                    or predictions.shape[2] != 5 + num_classes):
                raise RuntimeError("Invalid raw detector batch: expected floating BxNx(5+classes) predictions")
            predictions = predictions.float()
            if not torch.isfinite(predictions).all().item():
                raise RuntimeError("Invalid raw detector predictions: nonfinite values")
            probabilities = predictions[:, :, 4:]
            if not ((probabilities >= 0) & (probabilities <= 1)).all().item():
                raise RuntimeError("Invalid raw detector predictions: probabilities outside [0, 1]")
            outputs = postprocess(predictions, num_classes, conf_thre=min_cut, nms_thre=0.45)
        if len(outputs) != len(pending):
            raise RuntimeError(f"Invalid detector batch: expected {len(pending)} outputs, got {len(outputs)}")
        for (t, image), out in zip(pending, outputs):
            rows = np.empty((0, 7)) if out is None else out.cpu().numpy()
            if rows.ndim != 2 or rows.shape[1] != 7 or not np.isfinite(rows).all():
                raise RuntimeError(f"Invalid detector rows at {t:.2f}s: expected finite Nx7 values")
            keep = []
            for x0, y0, x1, y1, obj, cls_conf, cls in rows:
                if cls not in CLASSES or x1 <= x0 or y1 <= y0 or not (0 <= obj <= 1 and 0 <= cls_conf <= 1):
                    raise RuntimeError(f"Invalid detector row at {t:.2f}s: class, box, or confidence")
                name, score = CLASSES[int(cls)], float(obj * cls_conf)
                if score >= cutoffs[name]:
                    keep.append((int(cls), *(float(v / ratio) for v in (x0, y0, x1, y1)), score))
            players = [k for k in keep if k[0] == PLAYER]
            dets = sv.Detections(
                xyxy=np.array([k[1:5] for k in players], dtype=float).reshape(-1, 4),
                confidence=np.array([k[5] for k in players], dtype=float),
                class_id=np.full(len(players), PLAYER, dtype=int),
            )
            tracked = tracker.update_with_detections(dets)
            boxes = [[entry[0], *box_coordinates(entry[1:5]), round(entry[5], 3), -1]
                     for entry in keep if entry[0] != PLAYER]
            for box, score, tid in zip(tracked.xyxy, tracked.confidence, tracked.tracker_id):
                tid = int(tid)
                boxes.append([PLAYER, *box_coordinates(box), round(float(score), 3), tid])
                lab = torso_lab(image, box)
                if lab is not None:
                    colors.setdefault(tid, []).append(lab)
                span = spans.setdefault(tid, [t, t, 0])
                span[1], span[2] = t, span[2] + 1
            frames_out.append([t, boxes])
        pending.clear()

    next_log = 300  # seconds of game
    for t, image in read_frames(path, fps, info["width"], info["height"]):
        pending.append((t, image))
        if len(pending) == batch_size:
            flush()
            if t >= next_log:
                log(f"detected {t / 60:.0f} min")
                next_log += 300
    if pending:
        flush()

    groups = color_groups(colors)
    tracks = {
        str(tid): {"start": s, "end": e, "frames": n, "group": groups["track_group"].get(str(tid), "unsure"),
                   "color_lab": [round(float(v), 1) for v in np.median(colors[tid], axis=0)] if tid in colors else None}
        for tid, (s, e, n) in spans.items()
    }
    return {
        "version": 1,
        "model": model_version,
        "fps": fps,
        "classes": CLASSES,
        "box_format": "[class, x0, y0, x1, y1, score, track_id]; track_id is -1 for ball, referee and rim",
        "frame_size": list(output_size(info["width"], info["height"])),
        "group_centers_lab": groups["centers_lab"],
        "tracks": tracks,
        "frames": frames_out,
    }
