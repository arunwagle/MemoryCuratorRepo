"""Exercise local services and synthetic V2 media production from a reviewed C02 probe archive, offline."""

import argparse
import platform
import subprocess
import tempfile
from pathlib import Path

from build_mac_kit import LOCAL, prepare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    archive = parser.parse_args().archive.resolve(strict=True)
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        parser.error("Storage qualification requires an Apple Silicon development host")
    with tempfile.TemporaryDirectory(prefix="mc-studio-") as work:
        root = Path(work).resolve()
        python = prepare(archive, root)
        pg = root / "pg"
        # Never access login Keychain or inherit libpq environment overrides.
        subprocess.run(
            [
                python,
                "-B",
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests/integration",
                "-p",
                "test_*.py",
                "-v",
            ],
            cwd=LOCAL.parents[1],
            check=True,
            env={
                "HOME": str(root),
                "TMPDIR": str(root),
                "PATH": "/usr/bin:/bin",
                "MC_TEST_PG": str(pg),
                "LC_ALL": "C",
            },
        )


if __name__ == "__main__":
    main()
