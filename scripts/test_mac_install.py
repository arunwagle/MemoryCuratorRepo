"""Build and exercise a disposable native Mac kit. Test keys and fake credential broker only."""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from build_mac_kit import ROOT, assemble, inventory, prepare
from build_mac_launcher import build


def make_lab(root, stage):
    vault = root / "synthetic"
    vault.mkdir(mode=0o700)
    helper = stage / "pg/bin/keychain-helper"
    fake = root / "fixture-helper"
    fake.write_text(
        """#!/bin/sh
set -eu
umask 077
cd """
        + shlex.quote(str(vault))
        + """
case "$2" in *[!a-z0-9._]*) exit 2;; esac
case "$1" in
add) set -C; /bin/cat > "$2" ;;
get) /bin/cat "$2" ;;
*) exit 1 ;;
esac
"""
    )
    fake.chmod(0o700)
    kit = root / "kit"
    kit.mkdir(mode=0o700)

    def synthetic(path):
        for name, file in inventory(path):
            yield name, fake if file == helper else file

    with patch("build_mac_kit.inventory", synthetic):
        assemble(stage, kit, "0" * 40, 1)
    env = dict(os.environ, MC_DISPOSABLE_KIT=str(kit), GOPROXY="off")
    subprocess.run(
        [
            "go",
            "test",
            "-run",
            "^TestMacKitFixture$",
            "-count=1",
            "./internal/acquisition",
        ],
        cwd=ROOT / "bootstrap",
        env=env,
        check=True,
    )
    anchor = kit / "fixture-anchor.json"
    anchor.rename(root / "anchor.json")
    build(kit, root / "anchor.json", root / "bin", "0" * 40, 1)


def exercise(root):
    home = root / "Test Home"
    home.mkdir(mode=0o700)
    env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LC_ALL": "C"}
    binary = root / "bin/memory-curator-local"

    def call(*args, expected=0):
        result = subprocess.run(
            args, check=False, env=env, cwd=home, timeout=200, capture_output=True
        )
        if result.returncode != expected:
            raise RuntimeError((args[-2], result.stdout[:500], result.stderr[-250:]))
        return json.loads(result.stdout)

    def cmd(action):
        return call(
            sys.executable,
            "-B",
            "-c",
            "import sys;sys.path.insert(0,sys.argv.pop(1));from memory_curator_engine.cli import main;sys.exit(main())",
            str(ROOT),
            "local",
            action,
            "--json",
        )

    state = home / "Library/Application Support/MemoryCurator/state"
    if cmd("status")["state"] != "absent":
        raise RuntimeError("dirty_home")
    try:
        for action in ("setup", "start"):
            report = call(binary, "local", action, "--json")
            if not report["ready"]:
                raise RuntimeError("stack_not_ready")
            now = (state / "live.json").read_bytes()
            if action == "setup":
                first = now
            elif now != first:
                raise RuntimeError("duplicate_stack")
        if not cmd("doctor")["ready"]:
            raise RuntimeError("not_ready")
        if cmd("stop")["state"] != "stopped":
            raise RuntimeError("drain")
        if not call(binary, "local", "start", "--json")["ready"]:
            raise RuntimeError("restart")
    finally:
        if (
            (state / "live.json").exists()
            and json.loads((state / "services.json").read_bytes())["state"]
            in ("ready", "stopped")
            and cmd("stop")["state"] != "stopped"
        ):
            raise RuntimeError("shutdown_failed")
    print("Mac kit setup, reuse, observation, shutdown and restart passed.")


def installed_studio(lab, stage):
    """Exercise packaged modules without the checkout on sys.path or a real user home."""
    home = lab / "Test Home"
    root = home / "Library/Application Support/MemoryCurator"
    journal = json.loads((root / "state/installation.json").read_bytes())
    runtime = root / "runtimes" / journal["candidate_generation"]
    python = runtime / "python/bin/python3.12"
    subprocess.run(
        [
            python,
            "-I",
            "-B",
            "-m",
            "unittest",
            "discover",
            "-s",
            ROOT / "tests/integration",
            "-p",
            "test_studio.py",
            "-v",
        ],
        env={
            "HOME": str(home),
            "TMPDIR": str(lab),
            "PATH": "/usr/bin:/bin",
            "LC_ALL": "C",
            "MC_TEST_PG": str(stage / "pg"),
        },
        cwd=lab,
        check=True,
        timeout=600,
    )


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        lab = Path(directory).resolve()
        stage = lab / "build"
        stage.mkdir()
        prepare(Path(sys.argv[1]), stage)
        make_lab(lab, stage)
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests/resilience",
                "-v",
            ],
            cwd=ROOT,
            env={**os.environ, "MC_LAB_KIT": str(lab)},
            check=True,
        )
        installed_studio(lab, stage)
