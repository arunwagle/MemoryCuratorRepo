"""Bounded local renderer soak. Synthetic fixtures only, never release authority."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import imageio_ffmpeg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from memory_curator_engine.operations import host
from memory_curator_engine.operations.isolation import isolated
from memory_curator_engine.studio import production as worker

CYCLES = 24
SECONDS = 120


def run(root, index):
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    output = root / "partial.ts"
    cmd = [
        exe,
        "-nostdin",
        "-v",
        "error",
        "-re",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=640x360:rate=30",
        "-t",
        "15",
        "-c:v",
        "libx264",
        "-threads",
        "2",
        "-preset",
        "ultrafast",
        "-flush_packets",
        "1",
        str(output),
    ]
    if host.target() == host.LINUX:
        cmd = isolated(
            [
                sys.executable,
                "-IB",
                "-c",
                "import os,sys;os.execv(sys.argv[1],sys.argv[1:])",
                *cmd,
            ],
            [],
            root,
        )
    env = {"PATH": os.defpath}
    reason = ("render_cancelled", "render_timeout", "storage_budget")[index % 3]
    started = time.monotonic()
    with (
        patch.object(worker.activity, "in_activity", return_value=True),
        patch.object(worker.activity, "heartbeat"),
        patch.object(
            worker.activity,
            "is_cancelled",
            side_effect=lambda: (
                reason == "render_cancelled"
                and time.monotonic() - started >= 1
                and output.exists()
                and output.stat().st_size > 0
            ),
        ),
    ):
        try:
            with worker.guard.scratch(root, 1 if reason == "storage_budget" else 32):
                worker._spawn(cmd, root, env, 1 if reason == "render_timeout" else 12)
        except worker.Hold as exc:
            if str(exc) != reason:
                raise
        else:
            raise RuntimeError("fault_not_detected")
    size = output.stat().st_size
    time.sleep(0.3)
    if not size or output.stat().st_size != size:
        raise RuntimeError("writer_still_active")
    recovered = root / "recovered.ts"
    cmd[cmd.index("15")] = "0.5"
    cmd[-1] = str(recovered)
    worker._spawn(cmd, root, env, 8)
    subprocess.run(
        [exe, "-nostdin", "-v", "error", "-xerror", "-i", recovered, "-f", "null", "-"],
        check=True,
        timeout=8,
    )
    return reason


def main():
    if not host.supported():
        raise SystemExit("Supported native hosts only")
    start = time.monotonic()
    counts = {}
    print(
        json.dumps({"minimum_seconds": SECONDS, "cycles": CYCLES, "max_seconds": 300}),
        flush=True,
    )
    for index in range(CYCLES):
        if time.monotonic() - start > 270:
            raise RuntimeError("soak_budget")
        with tempfile.TemporaryDirectory() as tmp:
            reason = run(Path(tmp).resolve(), index)
            counts[reason] = counts.get(reason, 0) + 1
        time.sleep(max(0, start + (index + 1) * SECONDS / CYCLES - time.monotonic()))
        print(
            json.dumps(
                {
                    "completed": index + 1,
                    "seconds": round(time.monotonic() - start, 2),
                    "counts": counts,
                    "release_qualified": False,
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
