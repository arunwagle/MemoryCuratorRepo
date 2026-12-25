"""Local visual evidence. Machine observations remain separate from editorial facts."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from ..albums.books import photo
from ..common.media import PHOTO_EXTENSIONS
from ..discovery.index import read, save


def apple(paths):
    if not paths or sys.platform != "darwin" or not shutil.which("swift"):
        return {}
    try:
        result = subprocess.run(
            [
                "swift",
                "-module-cache-path",
                str(Path(tempfile.gettempdir()) / "memorycurator-swift-cache"),
                str(Path(__file__).with_name("observe.swift")),
            ],
            input=json.dumps([str(p) for p in paths]),
            text=True,
            capture_output=True,
            check=True,
            timeout=90 + len(paths) * 6,
        )
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        if len(rows) == len(paths):
            return dict(zip(paths, rows, strict=True))
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return {}


def observe(root, folder, report, data):
    dest = folder / "intelligence.json"
    if dest.exists():
        return read(dest)
    import cv2
    import numpy as np

    assets = {}
    for name, row in report["sources"].items():
        if row["status"] != "candidate":
            continue
        if Path(name).suffix.lower() in PHOTO_EXTENSIONS:
            assets[name] = [(root / name, {})]
        else:
            assets[name] = [
                (folder / "cache/vision-v1" / f["image"], f)
                for f in data.get("sources", {}).get(name, {}).get("frames", [])
            ]
    paths = [p for samples in assets.values() for p, _ in samples]
    for path in paths:
        if not path.resolve().is_relative_to(
            root
        ) and not path.resolve().is_relative_to((folder / "cache/vision-v1").resolve()):
            raise ValueError("Preview outside the trip workspace")
    native = apple(paths)
    warnings = []
    detector = None
    fallback = 0
    rows = {}
    for name, samples in assets.items():
        observations = []
        for path, frame in samples:
            entry = native.get(path)
            if not entry:
                fallback += 1
                entry = {"faces": None, "people": None, "text": [], "tags": []}
                try:
                    if detector is None:
                        model = (
                            Path(__file__).resolve().parents[2]
                            / "models/face_detection_yunet_2023mar.onnx"
                        )
                        detector = cv2.FaceDetectorYN_create(
                            str(model), "", (320, 320), 0.85
                        )
                    with photo(
                        root if not frame else folder.resolve(), path.resolve()
                    ) as im:
                        im.thumbnail((960, 960))
                        detector.setInputSize(im.size)
                        _, faces = detector.detect(
                            cv2.cvtColor(
                                np.asarray(im.convert("RGB")), cv2.COLOR_RGB2BGR
                            )
                        )
                        entry["faces"] = 0 if faces is None else len(faces)
                except (AttributeError, OSError, ValueError, cv2.error):
                    warnings.append(f"Face analysis unavailable for {name}")
            scene = next(iter(frame.get("labels", {})), "")
            observations.append({**entry, "time": frame.get("time"), "scene": scene})
        tags = list(
            dict.fromkeys(
                tag for f in observations for tag in [f["scene"], *f["tags"]] if tag
            )
        )
        faces = [f["faces"] for f in observations if f["faces"] is not None]
        people = [f["people"] for f in observations if f["people"] is not None]
        mood = ""
        if any(
            word in " ".join(tags) for word in ("laughing", "cheering", "celebration")
        ):
            mood = "celebratory"
        elif any(word in " ".join(tags) for word in ("resting", "sunset", "sunrise")):
            mood = "quiet"
        rows[name] = {
            "samples": observations,
            "max_faces": max(faces, default=None),
            "max_people": max(people, default=None),
            "tags": tags,
            "scene_mood": mood,
            "caption_hint": ", ".join(tags[:3]),
            "text": list(
                dict.fromkeys(line for f in observations for line in f["text"])
            ),
        }
    if fallback:
        warnings.append(
            f"Apple Vision unavailable on {fallback} samples. Using local face detection and available scene labels without OCR."
        )
    result = {"sources": rows, "warnings": list(dict.fromkeys(warnings))}
    from ..time_capsule.archive import table

    records = [{"file": name, **values} for name, values in rows.items()]
    for title, fields in [
        ("face_person_manifest", "file max_faces max_people"),
        ("emotion_mood_tags", "file scene_mood"),
        ("captions_descriptions", "file caption_hint text"),
        (
            "media_intelligence_manifest",
            "file max_faces max_people tags text scene_mood caption_hint",
        ),
    ]:
        (folder / (title + ".csv")).write_text(
            table(records, fields.split()), encoding="utf8"
        )
    save(dest, result)
    return result
