import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from memory_curator_engine import cli
from memory_curator_engine.automatic import create
from memory_curator_engine.discovery.index import read, save


class EditorialStages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.root = self.project / "Weekend"
        self.root.mkdir()
        self.source = self.root / "first.jpg"
        image = Image.new("RGB", (180, 100), "white")
        ImageDraw.Draw(image).rectangle((30, 10, 150, 90), fill="green")
        image.save(self.source)
        self.output = self.root / "MemoryCurator Output"

    def run_stage(self, stage):
        return create(self.root, self.project, stage=stage, only="albums")

    def test_review_and_delivery(self):
        original = self.source.read_bytes()
        (self.root / "bad.mp4").touch()
        self.run_stage("plan")
        base = next((self.project / ".hikes").glob("auto-*"))
        sheet = read(base / "contact-sheets/index.json")["p00001"]
        self.assertEqual(sheet["id"], self.source.name)
        self.assertTrue((base / "contact-sheets" / sheet["sheet"]).exists())
        self.assertFalse(self.output.exists())
        with self.assertRaises(ValueError):
            self.run_stage("deliver")
        self.run_stage("review")
        self.assertFalse(self.output.exists())
        book = base / "albums/book.json"
        save(book, {**read(book), "title": "Edited"})
        with self.assertRaises(ValueError):
            self.run_stage("deliver")
        self.run_stage("review")
        pdf = base / "albums/short.pdf"
        content = pdf.read_bytes()
        pdf.write_bytes(b"stale")
        with self.assertRaises(ValueError):
            self.run_stage("deliver")
        pdf.write_bytes(content)
        self.run_stage("deliver")
        self.assertEqual(
            (self.output / "Edition 01/Highlights.pdf").read_bytes(), content
        )
        self.source.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.run_stage("deliver")
        self.source.write_bytes(original)
        self.assertFalse((self.output / "Edition 02").exists())

    def test_inventory_supports_external_input_without_yaml(self):
        out = self.project / "rows.csv"
        with (
            patch(
                "sys.argv",
                [
                    "memory-curator",
                    "inventory",
                    "--input",
                    str(self.root),
                    "--output",
                    str(out),
                ],
            ),
            patch.object(cli, "load_config", side_effect=AssertionError),
        ):
            self.assertEqual(cli.main(), 0)
        self.assertIn("first.jpg", out.read_text())

    def test_auto_run_all_does_not_load_sample(self):
        with (
            patch("sys.argv", ["memory-curator", "run-all"]),
            patch.object(cli, "load_config", side_effect=AssertionError),
            patch("memory_curator_engine.automatic.create", return_value=0) as call,
        ):
            self.assertEqual(cli.main(), 0)
            self.assertTrue(call.call_args.args[2])

    def test_repo_assets_are_not_a_trip(self):
        code = self.root / "memory_curator_engine"
        code.mkdir()
        (code / "cli.py").touch()
        with self.assertRaises(ValueError):
            self.run_stage("plan")
        self.assertFalse(self.output.exists())
