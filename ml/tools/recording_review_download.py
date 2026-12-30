"""Package a verified visual review as ordinary images, with no HTML dependency."""

import argparse
import io
import json
import textwrap
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

try:
    from .recording_review import digest
except ImportError:
    from recording_review import digest


def build_download(packet, output):
    packet, output = Path(packet), Path(output)
    if output.exists():
        raise FileExistsError("Refusing to replace an existing image download")
    inventory = json.loads((packet / "inventory.json").read_bytes())
    verified = {}
    for filename, expected in inventory["files"].items():
        if Path(filename).name != filename or filename in (".", ".."):
            raise ValueError("Unsafe packet filename")
        payload = (packet / filename).read_bytes()
        if digest(payload) != expected:
            raise ValueError("Review packet asset hash changed")
        verified[filename] = payload
    review = json.loads(verified["review-template.json"])
    if review.get("status") != "awaiting_human_review_not_training_labels" or review.get("human_completeness_review") is not False or review.get("all_classes_reviewed") is not False:
        raise ValueError("Expected an unapproved review packet")
    files = {}
    for frame in review["frames"]:
        original = verified[frame["original"]]
        if digest(original) != frame["sha256"]:
            raise ValueError("Original frame hash differs from review template")
        files["01-originals/" + frame["original"]] = original
        with Image.open(io.BytesIO(verified[frame["draft_overlay"]])) as image:
            encoded = io.BytesIO()
            image.convert("RGB").save(encoded, format="JPEG", quality=96, subsampling=0)
        files["02-boxes/" + Path(frame["draft_overlay"]).with_suffix(".jpg").name] = encoded.getvalue()
    font = ImageFont.load_default(size=22)
    small_font = ImageFont.load_default(size=18)
    question_index = []
    for index, question in enumerate(review["questions"], 1):
        frame = next(item for item in review["frames"] if item["filename"] == question["filename"])
        with Image.open(io.BytesIO(verified[frame["original"]])) as image:
            clean = image.crop(question["crop_bounds_pixels"]).convert("RGB")
        with Image.open(io.BytesIO(verified[question["crop"]])) as image:
            marked = image.convert("RGB")
        if marked.size != clean.size:
            raise ValueError("Question crop dimensions do not match source")
        panel_width = max(480, clean.width)
        lines = textwrap.wrap(question["reason"], width=max(35, (panel_width * 2 - 60) // 11))
        header = 110 + len(lines) * 27
        sheet = Image.new("RGB", (panel_width * 2 + 60, header + clean.height + 100), "white")
        draw = ImageDraw.Draw(sheet)
        draw.text((20, 14), f"QUESTION {index}: {question['filename']} / {question['rectangle_id']}", font=font, fill="black")
        draw.text((20, 47), "DRAFT ONLY - not an approved training label", font=small_font, fill="#9b241b")
        for line_index, line in enumerate(lines):
            draw.text((20, 80 + line_index * 27), line, font=small_font, fill="black")
        draw.text((20, header - 27), "UNCHANGED SOURCE CROP", font=small_font, fill="black")
        draw.text((panel_width + 40, header - 27), "CURRENT DRAFT BOX", font=small_font, fill="black")
        sheet.paste(clean, (20, header))
        sheet.paste(marked, (panel_width + 40, header))
        draw.text((20, header + clean.height + 20), "Mark a correction, or reply: keep / remove / still unsure.", font=small_font, fill="black")
        draw.text((20, header + clean.height + 49), "Use the full original frame for context. Do not guess hidden body boundaries.", font=small_font, fill="black")
        encoded = io.BytesIO()
        sheet.save(encoded, format="PNG")
        name = f"03-start-here/question-{index:02d}.png"
        files[name] = encoded.getvalue()
        question_index.append(f"Question {index}: {question['filename']} / {question['rectangle_id']}")
    question_instructions = (
        "1. Open 03-start-here. Each numbered question image shows an unchanged crop beside its current draft box.\n"
        if review["questions"] else
        "1. Open 02-boxes alongside 01-originals. No unresolved question crops are included; every full frame still needs review.\n"
    )
    question_folder = (
        "03-start-here contains easy-to-read question sheets; crop pixels are not enlarged.\n"
        if review["questions"] else ""
    )
    guide = ("AIM FRAME REVIEW - START HERE\n\n"
             f"Frames: {len(review['frames'])}. Unresolved boxes: {len(review['questions'])}.\n\n"
             + question_instructions +
             "2. Open any image in Preview. Use Markup to draw a better box, cross out a false box, or circle a missed object.\n"
             "3. Send the marked image back in chat. Plain text is also fine: identify the frame filename and box ID, then describe the correction.\n"
             "4. If unsure, say so. No JSON editing or coordinate calculations are needed.\n\n"
             "01-originals contains unchanged full-resolution source JPEGs.\n"
             "02-boxes contains full-resolution JPEG viewing copies of the current overlays; zoom in for small box IDs.\n"
             + question_folder +
             "All files open independently. No HTML, server, account, or internet is needed.\n\n"
             "Yellow = uncertain; green = player; orange = ball; magenta = referee; cyan = rim.\n"
             "All boxes remain model-assisted drafts. Reviewing only question crops does NOT complete training approval.\n"
             "Check every included full frame for missed objects, duplicate people, wrong classes and boundaries before full approval.\n"
             "Full-frame overlay JPEGs are lossy viewing copies, not replacement source images or coordinates.\n"
             "No labels are approved or modified by opening or marking this download.\n\n" + "\n".join(question_index) + "\n")
    files["START-HERE.txt"] = guide.encode()
    files["source-binding.json"] = (json.dumps({"status": review["status"], "human_completeness_review": False,
        "all_classes_reviewed": False, "source_sha256": review["source_sha256"],
        "review_template_sha256": digest(verified["review-template.json"]),
        "builder_sha256": digest(Path(__file__).read_bytes()),
        "files": {name: digest(payload) for name, payload in sorted(files.items())}}, indent=2) + "\n").encode()
    output.mkdir(parents=True, exist_ok=False)
    archive = output / "AIM-Calvin-Trine-Frame-Review.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, payload in files.items():
            destination = output / "AIM-Calvin-Trine-Frame-Review" / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(payload)
            bundle.writestr("AIM-Calvin-Trine-Frame-Review/" + name, payload)
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    print(build_download(arguments.packet, arguments.output))


if __name__ == "__main__":
    main()
