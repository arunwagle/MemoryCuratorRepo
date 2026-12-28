"""Exercise the installed CLI offline against disposable, synthetic media."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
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


def inspect_outputs(workspace, draft, edition):
    """Measure the fixed two-day fixture from decoded outputs and source bindings."""
    import av

    def read(name):
        return json.loads((workspace / name).read_text(encoding="utf8"))

    days = ["2026-01-01", "2026-01-02"]
    coverage = read("coverage.json")
    assert coverage["days"] == days
    knowledge = read("knowledge.json")
    moments = knowledge["moments"]
    sources = knowledge["sources"]
    selections = coverage["selections"]
    assert len(selections) == 3
    reels = [
        mid
        for title, ids in selections.items()
        if title != "documentary"
        for mid in ids
    ]
    assert len(reels) == len(set(reels)) == 2
    references = 0
    for ids in (reels, selections["documentary"], read("timeline/selection.json")):
        assert [moments[mid]["day"] for mid in ids] == days
        for mid in ids:
            moment = moments[mid]
            source = sources[moment["file"]]
            assert source["key"] == moment["key"] and source["day"] == moment["day"]
            assert 0 <= moment["start"] < moment["end"] <= source["duration"]
            references += 1

    drift = []
    frames = 0
    silent = 0
    for name, item in draft.items():
        path = edition / name
        if path.suffix == ".pdf":
            data = path.read_bytes()
            assert data.startswith(b"%PDF-") and data.rstrip().endswith(b"%%EOF")
            assert b"/Type /Page" in data and b"startxref" in data
        if path.suffix != ".mp4":
            continue
        expected = 180 if name in ("Documentary.mp4", "Timeline.mp4") else 90
        folder = Path(item["path"]).parent
        scan = read(folder / "sanitation/scan.json")
        assert scan["frames"] == expected and scan["priority"] == 0
        assert not any(f["reason"] == "black borders" for f in scan["findings"])
        with av.open(str(path)) as media:
            (video,) = media.streams.video
            assert (video.width, video.height, video.average_rate) == (1920, 1080, 30)
            count = sum(1 for _ in media.decode(video=0))
            assert count == expected
            frames += count
        with av.open(str(path)) as media:
            (audio,) = media.streams.audio
            samples = 0
            audible = False
            for frame in media.decode(audio=0):
                samples += frame.samples
                audible |= bool(frame.to_ndarray().any())
            assert samples and audible == (not name.startswith("02 - "))
            silent += int(not audible)
            drift.append(abs(samples / audio.rate - count / 30))
    assert len(drift) == 4 and silent == 1
    assert max(drift) <= 1 / 30, drift
    return {
        "eligible_days": len(days),
        "covered_days": len(coverage["days"]),
        "verified_moment_references": references,
        "videos_decoded": len(drift),
        "frames_decoded": frames,
        "silent_video_outputs": silent,
        "max_audio_drift_ms": round(1000 * max(drift), 3),
        "priority_findings": 0,
    }


def run():
    if not __debug__:
        raise RuntimeError("Smoke assertions require Python without optimization")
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
        for key in ("OPENAI_API_KEY", "HF_TOKEN", "HUGGING_FACE_HUB_TOKEN"):
            env.pop(key, None)
        elapsed = {}
        sizes = []
        for step, stage in enumerate(("plan", "review", "deliver", "deliver")):
            start = time.monotonic()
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
            elapsed[f"{step + 1}_{stage}"] = round(time.monotonic() - start, 3)
            sizes.append(
                sum(
                    p.stat().st_size for p in (cwd / ".hikes").rglob("*") if p.is_file()
                )
            )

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
        metrics = inspect_outputs(workspace, draft, edition)
        metrics.update(
            stage_seconds=elapsed,
            max_stage_boundary_workspace_bytes=max(sizes),
            source_count=len(originals),
            outputs_per_edition=len(draft),
            verified_editions=2,
        )
        print(
            "Two days, seven files per edition, verified repeat delivery and unchanged originals."
        )
        print(json.dumps(metrics, sort_keys=True))
        return metrics


if __name__ == "__main__":
    run()
