import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

from memory_curator_engine.albums import books
from memory_curator_engine.cli import build_parser


class TripBooks(unittest.TestCase):
    def test_day_selection_and_safe_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "Ridge"
            root = folder / "photos"
            root.mkdir(parents=True)
            for i in range(3):
                im = Image.new("RGB", (240, 160), "white")
                ImageDraw.Draw(im).rectangle((50, 12, 160, 80), fill="navy")
                exif = Image.Exif()
                exif[306] = f"2026:05:0{1 + i // 2} 09:03:00"
                im.save(root / f"{i}.jpg", exif=exif)
            args = SimpleNamespace(photos=root, execute=False)
            out = folder / "albums"
            books.run(folder, args)
            plan = json.loads((out / "book.json").read_text())
            self.assertEqual(len(plan["review"]), 1)
            self.assertEqual(len(plan["complete"]), 2)
            self.assertFalse((out / "short.pdf").exists())
            with self.assertRaises(ValueError):
                books.run(folder, args)
            args.photos = None
            args.execute = True
            books.run(folder, args)
            for edition in ("short", "complete"):
                self.assertTrue(
                    (out / f"{edition}.pdf").read_bytes().startswith(b"%PDF")
                )
            previous = (out / "short.pdf").read_bytes()
            plan["complete"][0]["layout"] = "invalid"
            (out / "book.json").write_text(json.dumps(plan))
            with self.assertRaises(ValueError):
                books.run(folder, args)
            self.assertEqual(previous, (out / "short.pdf").read_bytes())

    def test_layout(self):
        ratios = [0.7, 1.7, 2, 0.5, 1.4, 1, 1.1, 1.2, 1.3]
        pages = books.groups(ratios)
        indices = [i for rows, _, _ in pages for row in rows for i in row]
        self.assertEqual(indices, list(range(len(ratios))))
        for rows, heights, scale in pages:
            self.assertLessEqual(sum(heights) * scale + 8 * (len(rows) - 1), 487.001)

    def test_trip_commands(self):
        for phase in ("album", "reel", "documentary"):
            args = build_parser().parse_args([phase + "-builder", "--trip", "Ridge"])
            self.assertEqual(args.trip, "Ridge")
            self.assertFalse(args.execute)
