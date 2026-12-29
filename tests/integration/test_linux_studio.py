"""Private platform boundaries. No external services or real credentials."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from memory_curator_engine.operations.credentials import (
    CredentialHold,
    FileBroker,
    generate,
    resolve_credential,
)
from memory_curator_engine.operations.isolation import isolated
from memory_curator_engine.operations.postgres_identity import Hold, birth_us


class Boundary(unittest.TestCase):
    def test_ancestor_limits(self):
        from memory_curator_engine.operations.resources import cgroup_capacity

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            group = root / "user" / "job"
            group.mkdir(parents=True)
            membership = root / "membership"
            membership.write_text("0::/user/job\n")
            (root / "memory.max").write_text("max")
            (group.parent / "memory.max").write_text(str(4096 * 2**20))
            (group.parent / "cpu.max").write_text("450000 100000")
            (group / "cpu.max").write_text("max 100000")
            self.assertEqual(cgroup_capacity(16, 16384, root, membership), (4, 4096))

    def test_provider_lookup(self):
        from memory_curator_engine.studio import transcription

        with (
            patch.object(sys, "platform", "linux"),
            patch.object(subprocess, "run") as run,
        ):
            run.return_value = subprocess.CompletedProcess([], 0, b"sk-fixture")
            self.assertEqual(transcription.keychain(), "sk-fixture")
            self.assertEqual(
                run.call_args.args[0][:2], ["/usr/bin/secret-tool", "lookup"]
            )
            run.return_value = subprocess.CompletedProcess([], 1, b"")
            with self.assertRaises(ValueError):
                transcription.keychain()

    def test_file_broker(self):
        with tempfile.TemporaryDirectory() as d:
            vault = FileBroker(Path(d))
            generate(vault, "test")
            secret = resolve_credential(vault, "test")
            with self.assertRaises(CredentialHold):
                generate(vault, "test")
            self.assertEqual(resolve_credential(vault, "test"), secret)
            path = next(Path(d).iterdir())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            path.chmod(0o644)
            with self.assertRaises(CredentialHold):
                vault.get("test")
            path.chmod(0o600)
            path.rename(path.parent / "other")
            path.symlink_to("other")
            with self.assertRaises(CredentialHold):
                vault.get("test")

    @unittest.skipUnless(sys.platform == "linux", "Linux kernel required")
    def test_identity(self):
        pid = os.getpid()
        self.assertGreater(birth_us(pid, Path("/proc/self/exe").resolve()), 0)
        with self.assertRaises(Hold):
            birth_us(pid, Path("/foreign"))

    @unittest.skipUnless(sys.platform == "linux", "Linux kernel required")
    def test_worker(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            work = root / "work"
            work.mkdir()
            (root / "secret").write_text("private")
            (root / "input").write_text("fixture")
            (work / "link").symlink_to(root / "secret")
            script = """import socket
from pathlib import Path
assert Path('../input').read_text()=='fixture'
Path('out').write_text('result')
for op in (lambda:Path('../input').write_text(''),lambda:Path('link').read_text(),lambda:Path('../secret').read_text(),socket.socket):
    try: op()
    except PermissionError: continue
    raise AssertionError('operation unexpectedly permitted')
"""
            subprocess.run(
                isolated([sys.executable, "-IB", "-c", script], [root / "input"], work),
                cwd=work,
                check=True,
            )
            self.assertEqual((work / "out").read_text(), "result")
