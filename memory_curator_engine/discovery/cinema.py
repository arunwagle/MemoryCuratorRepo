"""Compose a full-width trail film, a second angle and a caption band for phones."""

import argparse
import math
import tempfile
from pathlib import Path

from .index import read, save
from .pilot import FPS, audit, ff, plan, sequence


def band(edit, shot, path, caption=None):
    from PIL import Image, ImageDraw, ImageFont

    im = Image.new("RGBA", (1080, 704), (0, 0, 0, 0) if caption else "#0b2227")
    d = ImageDraw.Draw(im)

    def put(x, y, text, size, color, font=None):
        while True:
            face = ImageFont.truetype(font or edit["font"], size)
            if d.textlength(text, font=face) <= 881 or size <= 24:
                break
            size -= 1
        d.text((x, y), text, font=face, fill=color, anchor="lm")

    if caption:
        lines = caption.split("|")
        for i, line in enumerate(lines):
            put(68, 175 + 76 * i - 38 * (len(lines) - 1), line, 54, "#fffaf0")
    else:
        for i in range(36):
            points = [
                (
                    x,
                    round(
                        485
                        + i * 14
                        + 56 * math.sin(x / 120 + i * 0.035)
                        + 30 * math.cos(x / 68 + i * 0.07)
                        - x * 0.13
                    ),
                )
                for x in range(0, 1081, 4)
            ]
            d.line(points, fill="#18383a", width=2)
        gold = "#ffca71"
        put(68, 64, edit["day"] + "    /    " + shot["place"].upper(), 31, gold)
        if not shot.get("subs"):
            for j, line in enumerate(shot["note"].split("|")):
                put(65, 151 + 72 * j, line, 66, "#fffaf0", edit["serif"])
        d.line((68, 285, 948, 285), fill="#456060", width=2)
        d.line((68, 285, 68 + round(880 * shot["progress"]), 285), fill=gold, width=4)
        d.line(
            [(70, 359), (94, 324), (119, 359), (132, 341), (147, 359)],
            fill=gold,
            width=4,
        )
        put(173, 343, edit["account"], 32, "#e0ece7")
    im.save(path)


def render(root, shot, edit, work, out):
    inputs = []
    filters = []
    duration = shot["frames"] / FPS
    # Keep the complete source below the supporting shot, clear of app controls.
    for i, (name, start, center) in enumerate(shot["layers"]):
        inputs.extend(
            ["-ss", start, "-t", duration + 0.2, "-threads", 2, "-i", root / name]
        )
        if i == 0:
            framing = "scale=1080:608:force_original_aspect_ratio=decrease,pad=1080:608:(ow-iw)/2:(oh-ih)/2"
        else:
            width = round(1080 * shot.get("zoom", 1) / 2) * 2
            framing = f"scale={width}:-2,crop=1080:604:'max(0,min(iw-1080,iw*{center}-540))':(ih-oh)*{shot.get('vertical', 0.5)}"
        filters.append(
            f"[{i}:v]fps=30,{framing},setsar=1,tpad=stop_mode=clone:stop_duration=0.2[v{i}]"
        )
    filters.append(
        "[v1][v0]vstack=inputs=2,eq=contrast=1.025:saturation=1.09,pad=1080:1920:0:0[base]"
    )
    label = "base"
    for idx, (a, b, line) in enumerate([(0, duration, None), *shot.get("subs", [])], 2):
        png = work / f"overlay{idx}.png"
        band(edit, shot, png, line)
        inputs.extend(["-i", png])
        filters.append(
            f"[{label}][{idx}:v]overlay=0:1216:enable='between(t,{a},{b})'[c{idx}]"
        )
        label = f"c{idx}"
    ff(
        *inputs,
        "-filter_complex",
        ";".join(filters),
        "-map",
        f"[{label}]",
        "-frames:v",
        shot["frames"],
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        5,
        "-preset",
        "veryfast",
        "-crf",
        20,
        "-pix_fmt",
        "yuv420p",
        out,
    )


def prepare(data, story, edit):
    data, story = sequence(data, story, edit)
    shots = plan(data, story, edit)
    total = sum(s["frames"] for s in shots)
    for s in shots:
        if s.get("magnify") and len(s["layers"]) == 1 and s.get("zoom", 1) > 1:
            s["layers"].append(s["layers"][0].copy())
        if (
            len(s["layers"]) != 2
            or not s.get("place")
            or not (s.get("note") or s.get("subs"))
        ):
            raise ValueError(f"Missing second angle, place or copy at {s['id']}")
        if not 1 <= s.get("zoom", 1) <= 2 or not 0 <= s.get("vertical", 0.5) <= 1:
            raise ValueError("Invalid detail framing")
        s["progress"] = (round(s["at"] * FPS) + s["frames"]) / total
    return shots


def run(folder, recipe):
    edit = read(recipe)
    root = Path(read(folder / "settings.json")["input"])
    story = next(
        s
        for s in read(folder / "stories.json")["ranked"]
        if s["title"] == edit["title"]
    )
    shots = prepare(read(folder / "knowledge.json"), story, edit)
    out = recipe.parent
    save(out / "storyboard.json", shots)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work = Path(tmp)
        files = []
        for i, shot in enumerate(shots):
            print(i, shot["id"], flush=True)
            part = work / f"shot{i}.mp4"
            render(root, shot, edit, work, part)
            files.append(f"file '{part.name}'")
        (work / "list").write_text("\n".join(files))
        ff(
            "-f",
            "concat",
            "-i",
            work / "list",
            "-i",
            out / edit["master"],
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            work / "final.mp4",
        )
        report = audit(work / "final.mp4", shots)
        (work / "final.mp4").replace(out / "reel.mp4")
        save(out / "review.json", report)
        print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("recipe", type=Path)
    args = parser.parse_args()
    run(args.folder, args.recipe)
