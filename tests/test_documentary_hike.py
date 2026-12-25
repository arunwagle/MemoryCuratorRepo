import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from memory_curator_engine.cli import build_parser
from memory_curator_engine.discovery.index import read, save
from memory_curator_engine.documentary import hike


class HikeDocumentaryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.folder = self.project / ".hikes" / "Test"
        self.data = {"sources": {}, "moments": {}}
        for i in range(3):
            name = f"{i}.mp4"
            source = {
                "day": "Day 1" if i == 0 else "Day 2",
                "key": str(i),
                "duration": 15,
            }
            self.data["sources"][name] = source
            for j in range(2):
                self.data["moments"][f"{i}-{j}"] = {
                    **source,
                    "file": name,
                    "start": j * 6,
                    "end": j * 6 + 4,
                    "checked": True,
                    "frame": {"quality": 0.8 + j * 0.1},
                    "text": "walking",
                    "speech": "Ready?" if not j else "",
                }
        save(self.folder / "knowledge.json", self.data)
        self.book = {"font": "font.ttf"}
        self.story = {
            "title": "Morning",
            "hook": "Ready?",
            "why": "Start together",
            "ending": "Arrival",
            "chapters": [
                {
                    "title": "Leaving",
                    "purpose": "Set out",
                    "beats": [["0-0", "Opening"]],
                },
                {
                    "title": "Arriving",
                    "purpose": "Return",
                    "beats": [["1-1", "Closing"]],
                },
            ],
        }

    def args(self, *options):
        return build_parser().parse_args(
            ["documentary-builder", "--trip", "Test", *options]
        )

    def plan(self):
        return hike.compile_story(self.book, self.story, self.data, {})

    def test_plan_then_choose_one(self):
        with patch.object(hike, "render") as render:
            hike.run(self.args(), self.project)
            render.assert_not_called()
            board = read(self.folder / "documentaries.json")
            self.assertEqual(len(board["stories"]), 2)
            for story in board["stories"]:
                self.assertEqual(
                    [c["title"] for c in story["chapters"]], ["Day 1", "Day 2"]
                )
            with self.assertRaises(ValueError):
                hike.run(self.args("--execute"), self.project)
            title = board["stories"][0]["title"]
            hike.run(self.args("--execute", "--story", title), self.project)
            render.assert_called_once()
            self.assertEqual(render.call_args.args[1], self.folder / "documentaries")
            board["stories"][0]["hook"] = "New question"
            save(self.folder / "documentaries.json", board)
            with self.assertRaisesRegex(ValueError, "Plan"):
                hike.run(self.args("--execute", "--story", title), self.project)

    def test_full_coverage_and_callbacks(self):
        self.story["complete"] = True
        with self.assertRaisesRegex(ValueError, "Missing recordings"):
            self.plan()
        self.story.update(stills=["2.mp4"], callbacks=["0-0"])
        plan = self.plan()
        self.assertEqual(plan["unused"], [])
        self.assertEqual(plan["callbacks"][0]["start"], 2)
        self.assertEqual(plan["chapters"][1]["at"], 4)
        self.story["chapters"].pop()
        with self.assertRaisesRegex(ValueError, "Missing hike days"):
            self.plan()

    def test_excluded_day_and_invalid_cues(self):
        self.book["days"] = ["Day 1"]
        with self.assertRaisesRegex(ValueError, "excluded"):
            self.plan()
        self.book.pop("days")
        self.story["chapters"][0]["cues"] = [{"file": "a.wav", "at": 1, "seconds": 4}]
        with self.assertRaisesRegex(ValueError, "cue"):
            self.plan()

    def test_reject_changed_and_overlapping_evidence(self):
        self.data["moments"]["0-0"]["key"] = "stale"
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.plan()
        self.data["moments"]["0-0"]["key"] = "0"
        self.story["chapters"][1]["beats"].append(["0-0", "Same clip"])
        with self.assertRaisesRegex(ValueError, "Reused"):
            self.plan()

    def test_ambience_cannot_cross_days_or_run_past_source(self):
        self.book["shots"] = {"1-1": {"ambience": ["0.mp4", 0]}}
        with self.assertRaisesRegex(ValueError, "ambient"):
            self.plan()
        self.book["shots"]["1-1"]["ambience"] = ["1.mp4", 13]
        with self.assertRaisesRegex(ValueError, "ambient"):
            self.plan()
        self.book["shots"]["1-1"]["ambience"] = ["1.mp4", 0]
        self.assertEqual(self.plan()["shots"][1]["ambience"], ["1.mp4", 0])

    def test_pitch_reference(self):
        chapter = self.story["chapters"][0]
        beats = chapter.pop("beats")
        chapter["pitch"] = "Hike"
        plan = hike.compile_story(
            self.book, self.story, self.data, {"Hike": {"beats": beats}}
        )
        self.assertEqual(plan["shots"][0]["direction"], "Opening")

    def test_writer_and_selection_are_separate(self):
        with patch(
            "memory_curator_engine.documentary.pitches.consult",
            return_value={"stories": [self.story]},
        ) as writer:
            hike.run(self.args("--writer", "writer"), self.project)
            writer.assert_called_once()
            with self.assertRaisesRegex(ValueError, "new story board"):
                hike.run(self.args("--writer", "writer", "--execute"), self.project)
