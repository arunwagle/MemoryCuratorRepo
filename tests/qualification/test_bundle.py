"""Small offline fixtures for C02. No local service or download."""

import hashlib
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_local_bundle as builder


class Bundle(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root / "probe.zip"
        self.items = [
            {
                "path": "sample",
                "bytes": 4,
                "sha256": hashlib.sha256(b"test").hexdigest(),
            }
        ]
        (self.root / "sample").write_bytes(b"test")

    def test_inventory(self):
        self.assertEqual(set(builder.TARGETS), {"linux-x86_64", "macos-arm64"})
        for name in builder.TARGETS:
            raw, items = builder.load_lock(name)
            self.assertEqual(json.loads(raw)["target"], name)
            for item in items:
                self.assertGreater(item["bytes"], 0)
                self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")
                self.assertTrue(item["license"])
                self.assertTrue(item["url"].startswith("https://"))

    def test_unsafe_and_duplicate(self):
        name = "macos-arm64"
        data = json.loads(builder.load_lock(name)[0])
        path = self.root / builder.TARGETS[name]["lock"]
        path.parent.mkdir()
        with patch.object(builder, "LOCAL", self.root):
            for change in [
                "../sample",
                "/tmp/sample",
                "lock.json",
                data["artifacts"][1]["path"],
            ]:
                data["artifacts"][0]["path"] = change
                path.write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    builder.load_lock(name)

    def test_rebuild_and_wrong_lock(self):
        second = self.root / "second.zip"
        for archive in [self.archive, second]:
            builder.assemble(self.root, archive, b"v1", self.items)
            builder.verify(archive, b"v1", self.items)
        self.assertEqual(second.read_bytes(), self.archive.read_bytes())
        with self.assertRaises(ValueError):
            builder.verify(self.archive, b"v2", self.items)

    def test_corrupt_input(self):
        (self.root / "sample").write_bytes(b"fail")
        with self.assertRaises(ValueError):
            builder.assemble(self.root, self.archive, b"v1", self.items)

    def test_tampered_archive(self):
        with ZipFile(self.archive, "w") as archive:
            archive.writestr("lock.json", b"v1")
            archive.writestr("sample", b"fail")
        with self.assertRaises(ValueError):
            builder.verify(self.archive, b"v1", self.items)

    def test_wrong_cpu(self):
        header = bytes.fromhex("7f454c4602010100000000000000000002003e00")
        builder.check_header(header, "linux-x86_64")
        with self.assertRaises(ValueError):
            builder.check_header(header, "macos-arm64")
