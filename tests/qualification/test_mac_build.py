import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import build_mac_kit as kit
import build_mac_launcher as launcher
from mac_signing import DeveloperID


class MacRelease(unittest.TestCase):
    def test_production_requires_identity(self):
        with self.assertRaises(ValueError):
            DeveloperID("-", "UNKNOWN")
        with self.assertRaises(ValueError):
            launcher.build(None, None, None, "a" * 40, 1)
        with self.assertRaises(ValueError):
            kit.assemble(None, None, "a" * 40, 1)

    def test_build_rejects_kit_links_extra_entries_and_embedded_anchor(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            incoming = root / "in"
            incoming.mkdir()
            out = root / "candidate"
            anchor = root / "anchor"
            anchor.write_bytes(b"independent")
            for bad in ["runtime.zip", "unverified.command", "manifest.json"]:
                path = incoming / bad
                if bad == "runtime.zip":
                    path.symlink_to(anchor)
                else:
                    path.write_bytes(b"test")
                with self.assertRaises(ValueError):
                    launcher.build(
                        incoming,
                        path if bad == "manifest.json" else anchor,
                        out,
                        "0" * 40,
                        1,
                    )
                self.assertFalse(out.exists())
                path.unlink()

    def test_signed_pins(self):
        class Fixture:
            def sign(self, path):
                path.write_bytes(path.read_bytes() + b"signed")

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            assets = []
            for name in ("temporal-server", "temporal-sql-tool"):
                binary = root / name
                binary.write_bytes(bytes.fromhex("cffaedfe") + name.encode())
                assets.append(("temporal/" + name, binary))
            module = root / "temporal.py"
            old = " ".join(kit.sha(path) for _, path in assets)
            module.write_text(old)
            key = kit.SITE + "/operations/temporal.py"
            with patch.object(
                kit,
                "inventory",
                return_value=[
                    *assets,
                    (key, module),
                    ("sbom.json", kit.LOCAL / "locks/macos-arm64.json"),
                ],
            ):
                kit.assemble(root, root, "a" * 40, 1, Fixture())
            files = json.loads((root / "manifest.json").read_bytes())["Files"]
            self.assertEqual(module.read_text(), old)
            with ZipFile(root / "runtime.zip") as archive:
                self.assertEqual(
                    archive.read(key).decode(),
                    " ".join(kit.sha(path) for _, path in assets),
                )
            for name, path in assets:
                self.assertEqual(files[name]["SHA256"], kit.sha(path))
