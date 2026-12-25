import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from memory_curator_engine.cli import build_parser
from memory_curator_engine.discovery import command
from memory_curator_engine.discovery.editor import (
    overlap,
    packet,
    rank,
    validate,
    workshop,
)
from memory_curator_engine.discovery.index import inventory, knowledge, read, save
from memory_curator_engine.discovery.scout import arcs


def fixture():
    return {
        str(i): {
            "key": str(i),
            "file": f"{i}.mp4",
            "start": 0,
            "end": 4,
            "day": "Hike",
            "frame": {"quality": 0.8},
            "checked": True,
            "text": "trail",
            "speech": "",
        }
        for i in range(9)
    }


def story(name, ids):
    return {
        "title": name,
        "hook": "What happened?",
        "theme": name,
        "why": "Compare",
        "beats": [[i, "Cut"] for i in ids],
    }


class TestDiscovery(unittest.TestCase):
    def test_validation(self):
        m = fixture()
        self.assertIn("Unknown", validate(story("bad", "12x"), m))
        self.assertIn("Overlapping", validate(story("bad", "121"), m))
        self.assertFalse(overlap(m["0"], {"key": "0", "start": 4, "end": 10}))
        self.assertIsNone(validate(story("ok", "123"), m))

    def test_reuse_and_history(self):
        m = fixture()
        pitches = [
            ("test", story(n, ids))
            for n, ids in zip("abcd", ["012", "234", "345", "678"])
        ]
        history = [{"title": "old", "clips": [{"key": "7", "start": 2, "end": 3}]}]
        result = rank(pitches, m, history)
        self.assertEqual([s["title"] for s in result["ranked"]], ["a", "c"])
        self.assertNotIn("7", packet(m, history))
        self.assertEqual(len(result["rejected"]), 2)

    def test_writer_repair(self):
        m = fixture()

        def writer(request):
            if "feedback" in request:
                self.assertNotIn("1", request["evidence"])
                self.assertIn("Unknown", request["feedback"][0])
                return [story("fixed", "678")]
            return [story("bad", "12x"), story("kept", "012")]

        accepted, rounds = workshop(writer, packet(m, []), m, [])
        self.assertEqual(len(rounds), 2)
        self.assertEqual(len(accepted), 2)

    def test_scout_finds_chronological_arc(self):
        m = fixture()
        m["2"]["text"] = "steep climb"
        m["3"]["text"] = "panoramic mountain"
        m["4"]["speech"] = "we did it"
        pitch = next(p for p in arcs(m) if p["theme"] == "effort")
        self.assertEqual([i for i, _ in pitch["beats"]], ["2", "3", "4"])

    def test_source_change(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            file = root / "hike.mp4"
            file.write_bytes(b"first")
            first = inventory(root, root)
            file.write_bytes(b"second")
            self.assertNotEqual(first, inventory(root, root))
            with self.assertRaisesRegex(ValueError, "Missing day markers"):
                knowledge(root, first, {"days": {"other.mp4": "day"}}, {})

    def test_new_trip_cache_day_boundary_and_reservation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            out = root / ".hikes" / "New"
            for i in range(7):
                (root / f"{i}.MOV").write_bytes(bytes([i]))
            (root / "copy.MOV").write_bytes(bytes([0]))
            save(
                out / "settings.json",
                {"days": {"2.MOV": "Second"}, "account": "<friend>"},
            )

            def frames(path, dest):
                return {
                    "duration": 8,
                    "frames": [
                        {
                            "time": 2,
                            "image": "sample.jpg",
                            "quality": 0.8,
                            "labels": {"trail": 0.3},
                        }
                    ],
                }

            def speech(path, dest):
                return {"segments": [[1, 3, "Day two"]]}

            args = build_parser().parse_args(
                ["discover-stories", "--trip", "New", "--input", str(root)]
            )
            with (
                patch.object(command, "vision", return_value=frames),
                patch.object(command, "speech", return_value=speech),
            ):
                command.run(args, root)
            data = read(out / "knowledge.json")
            self.assertEqual(len(data["sources"]), 7)
            self.assertEqual(data["sources"]["2.MOV"]["day"], "Second")
            self.assertEqual(len(data["possible_announcements"]), 7)
            self.assertIn("&lt;friend&gt;", (out / "review.html").read_text())
            args.reserve = 1
            with (
                patch.object(command, "vision", side_effect=AssertionError),
                patch.object(command, "speech", side_effect=AssertionError),
            ):
                command.run(args, root)
            self.assertTrue(read(out / "history.json")[0]["clips"])


if __name__ == "__main__":
    unittest.main()
