"""Faults affect private fixture copies only."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class Contracts(unittest.TestCase):
    def test_l11(self):
        base = Path(os.environ["MC_LAB_KIT"]) / "bin"
        for mode in ("tamper", "wrong_target", "incomplete"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                home = root / "home"
                home.mkdir(mode=0o700)
                binary = root / "memory-curator-local"
                shutil.copy(base / binary.name, binary)
                kit = root / "offline-kit"
                shutil.copytree(base / kit.name, kit)
                if mode == "tamper":
                    with (kit / "runtime.zip").open("r+b") as f:
                        f.write(b"invalid")
                elif mode == "incomplete":
                    (kit / "timestamp.json").unlink()
                else:
                    manifest = kit / "manifest.json"
                    manifest.write_bytes(
                        manifest.read_bytes().replace(b"macos-arm64", b"unsupported")
                    )
                result = subprocess.run(
                    [binary, "local", "setup", "--json"],
                    cwd=home,
                    env={"HOME": str(home), "PATH": ""},
                    timeout=60,
                    check=False,
                    capture_output=True,
                )
                self.assertEqual(result.returncode, 3)
                self.assertFalse(json.loads(result.stdout)["ready"])
                self.assertFalse(
                    (
                        home / "Library/Application Support/MemoryCurator/runtimes"
                    ).exists()
                )
