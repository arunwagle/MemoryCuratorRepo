"""Exercise local services and synthetic V2 media production from a reviewed C02 probe archive, offline."""

import argparse
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from build_local_bundle import LOCAL, load_lock, unpack, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    archive = parser.parse_args().archive.resolve(strict=True)
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        parser.error("Storage qualification requires an Apple Silicon development host")
    raw, items = load_lock("macos-arm64")
    with tempfile.TemporaryDirectory(prefix="mc-studio-") as work:
        root = Path(work).resolve()
        # Pin the verified input between verification and extraction.
        copy = root / "probe.zip"
        shutil.copyfile(archive, copy)
        verify(copy, raw, items)
        python = unpack(root, copy, items)
        pg = root / "pg"
        # The pinned server package omits the offline cluster identity tool.
        wheel = next(i for i in items if i["role"] == "vector")
        with ZipFile(root / wheel["path"]) as source:
            tool = pg / "bin/pg_controldata"
            with tool.open("xb") as f:
                f.write(source.read("pgserver/pginstall/bin/pg_controldata"))
            tool.chmod(0o700)
        subprocess.run(
            [
                "/usr/bin/swiftc",
                "-warnings-as-errors",
                "-module-cache-path",
                root / "swift-cache",
                LOCAL / "postgres/Keychain.swift",
                "-o",
                pg / "bin/keychain-helper",
            ],
            check=True,
            timeout=120,
        )
        shutil.copy(LOCAL / "temporal/identity.cnf", root / "identity.cnf")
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
