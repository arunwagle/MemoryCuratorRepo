"""Focused C05 contracts. Full L01 and L02 still require real services."""

import fcntl
import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from memory_curator_engine.operations.locking import coordinator
from memory_curator_engine.operations.state import read_journal


@unittest.skipUnless(sys.platform == "darwin", "C05 is qualified here on macOS only")
class StagingContracts(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)
        self.journal = self.state / "installation.json"
        self.lock = self.state / "installation.lock"
        self.lock.touch(mode=0o600)
        self.journal.touch(mode=0o600)
        self.record = {
            "schema_version": 1,
            "installation_id": "1" * 32,
            "revision": 4,
            "active_generation": "",
            "previous_generation": "",
            "candidate_generation": "2" * 32,
            "phase": "staged",
            "artifact_sha256": "3" * 64,
            "manifest_sha256": "4" * 64,
            "release": 1,
        }
        self.write()

    def write(self):
        self.journal.write_text(json.dumps(self.record, separators=(",", ":")))

    def test_no_handoff_with_wrong_identity_revision_or_lock(self):
        other = self.state / "other"
        other.touch(mode=0o600)
        for path, identity, revision in (
            (self.lock, "0" * 32, 4),
            (self.lock, "1" * 32, 3),
            (other, "1" * 32, 4),
        ):
            with self.subTest(path=path, identity=identity, revision=revision):
                lock = os.open(path, os.O_RDWR)
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                state = os.open(self.state, os.O_RDONLY)
                with (
                    self.assertRaises(ValueError),
                    coordinator(lock, state, identity, revision),
                ):
                    self.fail("accepted stale handoff")
                for fd in (state, lock):
                    with self.assertRaises(OSError):
                        os.fstat(fd)

    def test_refuse_noncanonical_unknown_and_conflicting_state(self):
        fd = os.open(self.state, os.O_RDONLY)
        self.addCleanup(os.close, fd)
        original = self.record.copy()
        self.assertEqual(read_journal(fd).revision, 4)
        for changes in (
            {"schema_version": 2},
            {"active_generation": "2" * 32},
            {"phase": "running"},
            {"revision": True},
            {"extra": True},
            {"artifact_sha256": ""},
            {"previous_generation": "5" * 32},
        ):
            self.record = original | changes
            self.write()
            with self.assertRaises(ValueError):
                read_journal(fd)
        self.journal.write_text('{"revision":4,' + json.dumps(original)[1:])
        with self.assertRaises(ValueError):
            read_journal(fd)

    def test_refuse_linked_state(self):
        fd = os.open(self.state, os.O_RDONLY)
        self.addCleanup(os.close, fd)
        other = self.state / "other"
        self.journal.rename(other)
        self.journal.symlink_to(other)
        with self.assertRaises(OSError):
            read_journal(fd)
