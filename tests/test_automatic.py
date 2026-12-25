import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

from memory_curator_engine.automatic import create, day_number, days, inputs, reels
from memory_curator_engine.cli import build_parser
from memory_curator_engine.discovery.index import read, save


class AutomaticTrip(unittest.TestCase):
    def test_no_args(self):
        args = build_parser().parse_args(["create"])
        self.assertEqual(args.folder, Path.cwd())
        self.assertFalse(args.plan_only)

    def test_album_reruns_and_input_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "A long weekend"
            root.mkdir()
            p = root / "lake.jpg"
            im = Image.new("RGB", (160, 240), "white")
            ImageDraw.Draw(im).rectangle((45, 50, 80, 160), fill="blue")
            im.save(p)
            original = p.read_bytes()
            for folder in ("Instagram Reels", "Documentary", ".hikes", "Photo Albums"):
                (root / folder).mkdir()
                (root / folder / "old.mp4").touch()
            self.assertEqual(list(inputs(root)), [p])
            create(root, root, True)
            out = root / "MemoryCurator Output"
            self.assertFalse(out.exists())
            plan = next(root.glob(".hikes/auto-*/albums/book.json"))
            save(plan, {**read(plan), "title": "Edited title"})
            create(root, root)
            first = out / "Edition 01" / "Highlights.pdf"
            previous = first.read_bytes()
            create(root, root)
            self.assertEqual(read(plan)["title"], "Edited title")
            self.assertTrue((out / "Edition 02" / "Complete.pdf").is_file())
            self.assertEqual(previous, first.read_bytes())
            self.assertEqual(list(inputs(root)), [p])
            self.assertEqual(original, p.read_bytes())

    def test_day_sequence(self):
        t = datetime(2026, 1, 1)
        self.assertEqual(day_number("Day one start."), 1)
        self.assertEqual(day_number("Day 02/Camera"), 2)
        self.assertIsNone(day_number("holiday 2026"))
        labels = days(
            {
                "later": (t.replace(hour=11), 1),
                "early": (t, None),
                "next": (t.replace(day=2), None),
            }
        )
        self.assertEqual(list(labels.values()), ["Day 1", "Day 1", "2026-01-02"])

    def test_complementary_stories(self):
        data = {
            "moments": {
                str(i): {
                    "file": str(i),
                    "key": str(i),
                    "day": "Day 1",
                    "speech": "hello" if i % 2 else "",
                    "text": "lake",
                    "frame": {"quality": 0.8},
                    "start": 0,
                    "end": 3,
                }
                for i in range(6)
            }
        }
        stories = reels(data, {})
        self.assertEqual(
            [[k for k, _ in s["beats"]] for s in stories],
            [["0", "2", "4"], ["1", "3", "5"]],
        )

    def test_interleaved_camera_clocks(self):
        from unittest.mock import patch

        from memory_curator_engine.chronology import parse, timeline

        root = Path("/media")
        metadata = {
            "a.mp4": (parse("2026-12-06T02:30:00Z"), "creation_time", True),
            "z.jpg": (parse("2026:12:05 23:00:00-03:00"), "EXIF", None),
            "b.jpg": (parse("2026:12:06 00:05:00"), "EXIF", None),
        }
        with patch(
            "memory_curator_engine.chronology.capture",
            side_effect=lambda p: metadata[p.name],
        ):
            clock, warnings = timeline(root, [root / n for n in metadata])
        self.assertEqual(list(clock), ["z.jpg", "a.mp4", "b.jpg"])
        self.assertTrue(clock["a.mp4"]["time"].startswith("2026-12-05T23:30"))
        self.assertFalse(warnings)

    def test_camera_counter_for_reverse_exports(self):
        from memory_curator_engine.chronology import camera_order

        frames = {
            f"GX01000{i}.mp4": {"time": str(9 - i), "kind": "video"}
            for i in [4, 2, 3, 1]
        }
        warnings = []
        self.assertEqual(list(camera_order(frames, warnings)), sorted(frames))
        self.assertTrue(warnings)

    def test_short_edge_only(self):
        from memory_curator_engine.automatic import repair

        shots = [{"id": "a", "frames": 105, "layers": [[]]}]
        issue = {
            "id": "a",
            "score": 0.35,
            "reason": "possible lens obstruction",
            "first": 0,
            "last": 6,
        }
        opts = {}
        self.assertEqual(repair(shots, [issue], opts), {"a": [11, 0]})
        self.assertFalse(repair(shots, [issue], opts))
        self.assertFalse(repair(shots, [{**issue, "first": 10, "last": 70}], {}))
