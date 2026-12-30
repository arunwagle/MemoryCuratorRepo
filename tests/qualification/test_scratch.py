"""Disposable crash and cleanup probes. Never access a real installation."""

import fcntl
import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from memory_curator_engine.operations import scratch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import private_studio as launcher


class ScratchTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / "studio"
        self.root.mkdir(mode=0o700)
        for p in (
            patch.object(launcher.host, "studio_home", return_value=self.root),
            patch.object(launcher.host, "supported", return_value=True),
            patch.object(launcher, "TARGET", launcher.host.MAC),
        ):
            p.start()
            self.addCleanup(p.stop)
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)

    def invoke(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "argv", ["studio", *args]),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            self.assertEqual(launcher.main(), 0)
        return json.loads(out.getvalue()), err.getvalue()

    def abandon(self, parent):
        code = """import os, sys
from memory_curator_engine.operations.scratch import temporary
with temporary(sys.argv[1]) as (path, fd):
    (path / 'partial').write_bytes(b'x' * 1000)
    print(path, flush=True)
    os._exit(0)
"""
        return Path(
            subprocess.check_output(
                [sys.executable, "-B", "-c", code, parent],
                cwd=Path(__file__).resolve().parents[2],
                text=True,
            ).strip()
        )

    def test_finish_failure_live_and_busy(self):
        with scratch.temporary(self.root) as (live, _):
            result, _ = self.invoke("cleanup", "--apply")
            self.assertTrue(live.exists())
            self.assertEqual(result["skipped"], 1)
        self.assertFalse(live.exists())
        with (
            self.assertRaises(RuntimeError),
            scratch.temporary(self.root) as (partial, _),
        ):
            raise RuntimeError
        self.assertFalse(partial.exists())
        fd = os.open(self.root, os.O_RDONLY)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        with self.assertRaises(BlockingIOError):
            self.invoke("cleanup", "--apply")

    def test_crash_preview_apply_and_replay(self):
        work = self.root
        for name in ("installation", "studio", "a" * 32, "b" * 32, "reels"):
            work = work / name
            work.mkdir(mode=0o700)
        orphan = self.abandon(work)
        for name in (
            "approved",
            "checkpoint",
            "memorycurator-swift-cache",
            ".render-legacy",
        ):
            (work / name).mkdir(mode=0o700)
        source = self.home / "original"
        source.write_bytes(b"keep")
        (orphan / "link").symlink_to(source)
        result, _ = self.invoke("cleanup")
        self.assertEqual(result["eligible"], 1)
        self.assertGreaterEqual(result["eligible_bytes"], 1000)
        self.assertTrue(orphan.exists())
        result, _ = self.invoke("cleanup", "--apply")
        self.assertEqual(result["removed_bytes"], result["eligible_bytes"])
        self.assertFalse(orphan.exists())
        self.assertEqual(len(list(work.iterdir())), 4)
        self.assertEqual(source.read_bytes(), b"keep")
        self.assertEqual(self.invoke("cleanup", "--apply")[0]["removed"], 0)

    def test_no_cleanup_by_name_or_outside_owned_paths(self):
        outside = self.abandon(self.home)
        (self.root / outside.name).symlink_to(outside)
        fake = self.root / (".render-mc-" + "a" * 32)
        fake.mkdir(mode=0o700)
        (fake / scratch._MARKER).write_text("forged")
        (self.root / "dependencies").symlink_to(self.home)
        result, _ = self.invoke("cleanup", "--apply")
        self.assertEqual(result["removed"], 0)
        self.assertTrue(fake.exists() and outside.exists())

    def test_doctor_preserves_and_setup_sweeps(self):
        orphan = self.abandon(self.root)
        (self.root / "installation").mkdir(mode=0o700)
        with (
            patch.object(launcher, "load_lock", return_value=(b"", [])),
            patch.object(launcher, "validate"),
        ):
            self.invoke("doctor")
            self.assertTrue(orphan.exists())
            self.invoke("setup")
            self.assertFalse(orphan.exists())

    def test_prompt_quote_before_start_and_private_tmp(self):
        (self.root / "installation").mkdir(mode=0o700)
        collection = self.home / "trip"
        collection.mkdir()
        (collection / "trail.jpg").touch()
        dirs = []

        def child(*args, **kwargs):
            self.assertIn("Whole-run estimate $", sys.stderr.getvalue())
            self.assertIn("Highlights.pdf  $", sys.stderr.getvalue())
            self.assertNotIn("Whole-run estimate $0.00", sys.stderr.getvalue())
            self.assertNotIn("reels  $", sys.stderr.getvalue())
            path = Path(kwargs["env"]["TMPDIR"])
            self.assertEqual(path.parent, self.root)
            self.assertTrue(path.is_dir())
            dirs.append(path)
            print("{}")
            return subprocess.CompletedProcess([], 0)

        with (
            patch.object(launcher, "load_lock", return_value=(b"", [])),
            patch.object(launcher, "validate"),
            patch.object(launcher.subprocess, "run", side_effect=child),
        ):
            self.invoke("create", str(collection), "--request", "a photo album")
        self.assertFalse(dirs[0].exists())
