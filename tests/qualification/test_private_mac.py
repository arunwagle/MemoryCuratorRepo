"""Local checkout trust, acquisition and integrity checks without internet or Keychain."""

import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import private_studio as mac


class SourceBuild(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.item = {
            "path": "macos-arm64/package.whl",
            "url": "https://files.pythonhosted.org/package.whl",
            "sha256": mac.sha(b"ok"),
            "bytes": 2,
        }

    def test_fetch_nested_and_reuse(self):
        def download(args, **kw):
            self.assertTrue(kw["check"])
            self.assertEqual(kw["env"], mac.ENV)
            self.assertIn("--proto-redir", args)
            args[args.index("-o") + 1].write_bytes(b"ok")

        with patch.object(mac.subprocess, "run", side_effect=download) as run:
            mac.fetch(self.root, self.item)
            mac.fetch(self.root, self.item)
            self.assertEqual(run.call_count, 1)
            (self.root / self.item["path"]).write_bytes(b"xx")
            mac.fetch(self.root, self.item)
            self.assertEqual(run.call_count, 2)

    def test_reject_bad_bytes_or_origin(self):
        def wrong(args, **kw):
            args[args.index("-o") + 1].write_bytes(b"xx")

        with patch.object(mac.subprocess, "run", side_effect=wrong) as run:
            for changes in (
                {"url": "http://github.com/a"},
                {"url": "https://example.org/a"},
                {"path": "../not-safe"},
                {},
            ):
                with self.assertRaises(ValueError):
                    mac.fetch(self.root, {**self.item, **changes})
            self.assertEqual(run.call_count, 1)
            self.assertFalse((self.root / self.item["path"]).exists())

    def test_no_cache_link(self):
        (self.root / "macos-arm64").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            mac.fetch(self.root, self.item)

    def test_generation_and_runtime_integrity(self):
        raw = b"lock"
        state = mac.private(self.root / "state")
        generation = uuid4().hex
        identity = uuid4().hex
        folder = mac.private(mac.private(self.root / "runtimes") / generation)
        binary = folder / "python/bin/python3.12"
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"interpreter")
        binary.chmod(0o500)
        manifest = mac.encoded(
            {
                "SHA256": mac.sha(raw),
                "profile": "private-source-v1",
                "Files": {
                    "python/bin/python3.12": {
                        "SHA256": mac.sha(binary.read_bytes()),
                        "mode": 0o500,
                    }
                },
            }
        )
        (state / "manifest.json").write_bytes(manifest)
        (state / "installation.json").write_text(
            json.dumps(
                {
                    "candidate_generation": generation,
                    "manifest_sha256": mac.sha(manifest),
                    "installation_id": identity,
                    "artifact_sha256": mac.sha(raw),
                }
            )
        )
        marker = folder / "generation.json"
        marker.write_bytes(
            mac.encoded([identity, generation, mac.sha(manifest), mac.sha(raw)])
        )
        self.assertEqual(mac.validate(self.root, raw), binary)
        with self.assertRaises(ValueError):
            mac.validate(self.root, b"other")
        extra = folder / "other"
        extra.write_bytes(b"unexpected")
        with self.assertRaises(ValueError):
            mac.validate(self.root, raw)
        extra.unlink()
        original = marker.read_bytes()
        marker.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            mac.validate(self.root, raw)
        marker.write_bytes(original)
        binary.chmod(0o700)
        binary.write_bytes(b"replaced")
        binary.chmod(0o500)
        with self.assertRaises(ValueError):
            mac.validate(self.root, raw)
        binary.unlink()
        with self.assertRaises(ValueError):
            mac.validate(self.root, raw)

    def test_media_reader_disables_bytecode_in_subprocess(self):
        from memory_curator_engine.discovery import av_worker

        self.assertEqual(mac.ENV["PYTHONDONTWRITEBYTECODE"], "1")
        with patch.object(av_worker.subprocess, "Popen") as spawn, av_worker.session():
            args = spawn.call_args.args[0]
            self.assertIn("-B", args[: args.index("-m")])
