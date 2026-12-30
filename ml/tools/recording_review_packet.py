"""Create an offline visual packet from source-verified partial box reviews."""

import argparse
import html
import io
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

try:
    from .recording_review import build_review, corrected_drafts, digest
except ImportError:
    from recording_review import build_review, corrected_drafts, digest


COLORS = {"ball": "#ff7518", "player": "#00e676", "referee": "#ff52ed", "rim": "#00dcff"}


def pixel_bounds(rectangle):
    value = rectangle["value"]
    width, height = rectangle["original_width"], rectangle["original_height"]
    return (value["x"] * width / 100, value["y"] * height / 100,
            (value["x"] + value["width"]) * width / 100,
            (value["y"] + value["height"]) * height / 100)


def draw_box(image, rectangle, uncertain=False, offset=(0, 0)):
    label = rectangle["value"]["rectanglelabels"][0]
    left, top, right, bottom = pixel_bounds(rectangle)
    left, right = left - offset[0], right - offset[0]
    top, bottom = top - offset[1], bottom - offset[1]
    color = "#ffff00" if uncertain else COLORS[label]
    draw = ImageDraw.Draw(image)
    draw.rectangle((left, top, right, bottom), outline=color, width=3)
    text = f'{rectangle["id"]} {label}' + (" UNRESOLVED" if uncertain else "")
    position = (max(0, left), max(0, top - 14))
    draw.rectangle(draw.textbbox(position, text), fill="black")
    draw.text(position, text, fill=color)


def build_packet(package, drafts, decisions, frames_root, output):
    package, drafts, decisions, frames_root, output = map(Path, (package, drafts, decisions, frames_root, output))
    if output.exists():
        raise FileExistsError("Refusing to replace an existing review packet")
    ledger = build_review(package, drafts, decisions, frames_root)
    tasks = corrected_drafts(drafts, ledger, package)
    manifest = json.loads((package / "manifest.json").read_bytes())
    frame_directory = frames_root / manifest["game_id"]
    unresolved = {(item["filename"], item["rectangle_id"]): item for item in ledger["decisions"] if item["decision"] == "uncertain"}
    assets, frames, questions, sections = {}, [], [], []
    for index, (record, task) in enumerate(zip(manifest["frames"], tasks)):
        source = (frame_directory / record["filename"]).resolve()
        if not source.is_relative_to(frames_root.resolve()):
            raise ValueError("Frame path escapes the frame directory")
        raw = source.read_bytes()
        if digest(raw) != record["sha256"]:
            raise ValueError("Source frame changed during review preparation")
        with Image.open(io.BytesIO(raw)) as opened:
            opened.load()
            if opened.size != (record["width"], record["height"]):
                raise ValueError("Decoded source dimensions differ from manifest")
            image = opened.convert("RGB")
        clean_name, overlay_name = f"frame-{index:03d}-original.jpg", f"frame-{index:03d}-draft.png"
        assets[clean_name] = raw
        overlay = image.copy()
        for rectangle in task["predictions"][0]["result"]:
            draw_box(overlay, rectangle, (record["filename"], rectangle["id"]) in unresolved)
        encoded = io.BytesIO()
        overlay.save(encoded, format="PNG")
        assets[overlay_name] = encoded.getvalue()
        frame = {**record, "original": clean_name, "draft_overlay": overlay_name,
                 "draft_boxes": len(task["predictions"][0]["result"]),
                 "completeness_review": "not_reviewed", "missing_objects": [], "boundary_corrections": []}
        frames.append(frame)
        sections.append(f'<section><h2>Frame {index:03d}: {html.escape(record["filename"])} · {record["recording_second"]} recording seconds</h2>'
                        f'<p>{frame["draft_boxes"]} draft boxes. Check every visible ball, player, referee and rim, including unboxed objects.</p>'
                        f'<a href="{clean_name}">Open unchanged original at full resolution</a><br>'
                        f'<a href="{overlay_name}"><img src="{overlay_name}" alt="Frame {index:03d} partial draft boxes"></a>')
        for rectangle in task["predictions"][0]["result"]:
            decision = unresolved.get((record["filename"], rectangle["id"]))
            if decision is None:
                continue
            left, top, right, bottom = pixel_bounds(rectangle)
            padding = max(64, math.ceil(max(right - left, bottom - top) / 2))
            bounds = (max(0, math.floor(left) - padding), max(0, math.floor(top) - padding),
                      min(image.width, math.ceil(right) + padding), min(image.height, math.ceil(bottom) + padding))
            crop = image.crop(bounds)
            crop_name = f"question-{len(questions) + 1:02d}.png"
            draw_box(crop, rectangle, True, bounds[:2])
            encoded = io.BytesIO()
            crop.save(encoded, format="PNG")
            assets[crop_name] = encoded.getvalue()
            question = {"filename": record["filename"], "frame_sha256": record["sha256"],
                        "rectangle_id": rectangle["id"], "source_recording_second": record["recording_second"],
                        "draft_bounds_pixels": list(pixel_bounds(rectangle)), "crop_bounds_pixels": list(bounds),
                        "crop": crop_name, "reason": decision["reason"], "reviewer_decision": None, "reviewer_notes": ""}
            questions.append(question)
            sections.append(f'<h3>Question {len(questions)}: {html.escape(rectangle["id"])}</h3>'
                            f'<p>{html.escape(decision["reason"])}</p><a href="{crop_name}"><img class="crop" src="{crop_name}" '
                            f'alt="Native-resolution context for question {len(questions)}"></a>'
                            '<p>Reply with keep, reject, corrected class/bounds, or still uncertain. Do not infer hidden body parts.</p>')
        sections.append("</section>")
    review = {"status": "awaiting_human_review_not_training_labels", "human_completeness_review": False,
              "all_classes_reviewed": False, "source_sha256": ledger["source_sha256"],
              "package_manifest_sha256": ledger["package_manifest_sha256"],
              "predictions_sha256": ledger["predictions_sha256"], "decisions_sha256": ledger["decisions_sha256"],
              "frames": frames, "questions": questions}
    page = ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            '<title>Source-bound draft label review</title><style>body{font:17px system-ui;max-width:1400px;margin:24px auto;padding:0 16px;'
            'color:#eee;background:#151515}a{color:#80d8ff}img{max-width:100%;height:auto}img.crop{max-width:min(100%,800px)}'
            'section{border-top:1px solid #777;margin-top:32px;padding-top:16px}</style><h1>Partial draft review — not training labels</h1>'
            f'<p>{len(frames)} frames; {len(questions)} unresolved boxes. Yellow = unresolved. Green = player; orange = ball; '
            'magenta = referee; cyan = rim. Other boxes are also unapproved.</p>'
            '<p><strong>Reviewing only the questions does not complete training-label approval.</strong> Check every frame for missed objects, '
            'wrong classes, duplicate people, and box boundaries. Use original links for unobstructed, full-resolution inspection. '
            'Include only visible extents until an annotation convention is agreed; flag occlusions instead of guessing.</p>'
            '<p>This is a read-only packet. Send notes using frame and box IDs, or edit a copy of <a href="review-template.json">review-template.json</a>. '
            'There is no automatic approval or training export. No internet connection is required.</p>' + ''.join(sections) + '</html>')
    assets["index.html"] = page.encode()
    assets["review-template.json"] = (json.dumps(review, indent=2, allow_nan=False) + "\n").encode()
    assets["editable-drafts.json"] = (json.dumps(tasks, indent=2, allow_nan=False) + "\n").encode()
    inventory = {"status": review["status"], "source_sha256": ledger["source_sha256"],
                 "tool_sha256": digest(Path(__file__).read_bytes()),
                 "files": {name: digest(payload) for name, payload in sorted(assets.items())}}
    output.mkdir(parents=True, exist_ok=False)
    for name, payload in assets.items():
        (output / name).write_bytes(payload)
    (output / "inventory.json").write_text(json.dumps(inventory, indent=2) + "\n")
    return review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for argument in ("package", "drafts", "decisions", "frames-root", "output"):
        parser.add_argument("--" + argument, required=True, type=Path)
    arguments = parser.parse_args()
    result = build_packet(arguments.package, arguments.drafts, arguments.decisions, arguments.frames_root, arguments.output)
    print(json.dumps({"status": result["status"], "frames": len(result["frames"]), "questions": len(result["questions"])}))


if __name__ == "__main__":
    main()
