"""Create neutral camera files. Scenario labels stay outside the application."""

import json
from datetime import datetime
from pathlib import Path
from shutil import copyfile

import numpy as np
from PIL import Image

BASELINE = json.loads(
    (Path(__file__).parent / "expected/v1.json").read_text(encoding="utf8")
)


def make_collection(root, case):
    # Use original capture tags so filesystem date and creation order cannot decide.
    rng = np.random.default_rng(137)
    for name, stamp in reversed(case["captures"]):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        frame = rng.integers(32, 224, (90, 160), dtype=np.uint8)
        image = Image.fromarray(frame).resize((480, 270))
        tags = Image.Exif()
        tags[36867] = datetime.fromisoformat(stamp).strftime("%Y:%m:%d %H:%M:%S")
        image.save(path, exif=tags)
    for name, original in case.get("copies", {}).items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(root / original, target)


def make_video(root, *, audio=False):
    """A five-second 16:9 source with a known date and optional noise track."""
    import subprocess

    import imageio_ffmpeg

    photo = next(root.rglob("*.jpg"))
    path = root / ("20260101_100000.mp4" if audio else "20260102_100000.mp4")
    noise = (
        ["-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.04:duration=5:seed=42"]
        if audio
        else []
    )
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-nostdin",
            "-loop",
            "1",
            "-i",
            str(photo),
            *noise,
            "-t",
            "5",
            "-r",
            "30",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            str(path),
        ],
        timeout=30,
        check=True,
    )
    return path
