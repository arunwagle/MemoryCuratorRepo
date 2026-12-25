"""Exercise the installed CLI offline against disposable, synthetic media."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

import imageio_ffmpeg
import numpy as np
from PIL import Image


def hashes(root):
    return {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.iterdir()
        if p.is_file()
    }


def run():
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp).resolve()
        trip = cwd / "Weekend trip"
        trip.mkdir()
        rng = np.random.default_rng(137)
        for day in (1, 2):
            frame = rng.integers(40, 220, size=(90, 160), dtype=np.uint8)
            photo = trip / f"2026010{day}_090000.jpg"
            Image.fromarray(frame).resize((640, 360)).convert("RGB").save(
                photo, quality=95
            )
            audio = (
                [
                    "-f",
                    "lavfi",
                    "-i",
                    "anoisesrc=color=pink:amplitude=0.04:duration=3:seed=42",
                ]
                if day == 1
                else []
            )
            subprocess.run(
                [
                    imageio_ffmpeg.get_ffmpeg_exe(),
                    "-v",
                    "error",
                    "-loop",
                    "1",
                    "-i",
                    str(photo),
                    *audio,
                    "-t",
                    "3",
                    "-r",
                    "30",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:v",
                    "libx264",
                    str(trip / f"2026010{day}_100000.mp4"),
                ],
                check=True,
            )
        (trip / "copy.jpg").write_bytes(photo.read_bytes())
        originals = hashes(trip)
        env = {
            **os.environ,
            "HF_HOME": str(cwd / "models"),
            "HF_HUB_OFFLINE": "1",
            "HF_HUB_CACHE": str(cwd / "hub"),
        }
        for stage in ("plan", "review", "deliver", "deliver"):
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "memory_curator_engine",
                    "create",
                    str(trip),
                    "--stage",
                    stage,
                ],
                cwd=cwd,
                env=env,
                timeout=300,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            if (
                result.returncode
                or "Class AVFFrameReceiver is implemented in both" in result.stderr
            ):
                raise RuntimeError(result.stderr)

        (workspace,) = (cwd / ".hikes").glob("auto-*")
        brief = json.loads((workspace / "brief.json").read_text())
        assert brief["exact_copies"] == 1 and len(brief["day_labels"]) == 2, brief
        sources = json.loads((workspace / "knowledge.json").read_text())["sources"]
        assert [row["silent"] for row in sources.values()] == [False, True]
        assert hashes(trip) == originals
        draft = json.loads((workspace / "review-draft.json").read_text())["files"]
        assert {
            "Timeline.mp4",
            "Documentary.mp4",
            "Highlights.pdf",
            "Complete.pdf",
            "Time Capsule.zip",
        } <= draft.keys()
        assert len(draft) == 7, draft.keys()
        for n in (1, 2):
            edition = trip / "MemoryCurator Output" / f"Edition {n:02d}"
            assert hashes(edition) == {k: v["sha256"] for k, v in draft.items()}
            with ZipFile(edition / "Time Capsule.zip") as archive:
                assert archive.testzip() is None
                assert len(json.loads(archive.read("search_index.json"))) == len(
                    originals
                )
        print(
            "Two days, seven files per edition, verified repeat delivery and unchanged originals."
        )


if __name__ == "__main__":
    run()
