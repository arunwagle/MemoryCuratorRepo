"""Actions-only synthetic fixture with visible worker diagnostics and no user inputs."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo))
from memory_curator_engine.operations.isolation import isolated


def main():
    root = Path(os.environ["RUNNER_TEMP"]) / "private-home"
    if root.resolve() != Path.home() or os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("disposable CI home required")
    source = root / "trip"
    for n in range(4):
        with (source / f"20260101_12000{n}.jpg").open("xb") as out:
            Image.effect_noise((640, 360), 45 + n).convert("RGB").save(
                out, "JPEG", quality=95
            )
    code = """import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from memory_curator_engine.automatic import create
sys.exit(create(Path(sys.argv[2]),Path.cwd(),False,only='albums',stage='plan',reuse_analysis=True))
"""
    with TemporaryDirectory(dir=root) as work:
        cmd = isolated(
            [sys.executable, "-IB", "-c", code, repo, source],
            [repo / "memory_curator_engine", source],
            work,
        )
        subprocess.run(
            cmd,
            cwd=work,
            env={
                "HOME": work,
                "PATH": "/usr/bin:/bin",
                "TMPDIR": work,
                "LC_ALL": "C",
                "HF_HUB_OFFLINE": "1",
                "OPENBLAS_NUM_THREADS": "1",
            },
            check=True,
        )


if __name__ == "__main__":
    main()
