import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from memory_curator_engine import automatic, cli
from memory_curator_engine.common.phase_runner import run_memory_phase
from memory_curator_engine.common.phases import PHASES_BY_COMMAND
from memory_curator_engine.discovery.index import read, save
from memory_curator_engine.selected_timeline import trip
from memory_curator_engine.time_capsule.archive import build
from memory_curator_engine.vision import observations


class Memory(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name).resolve()
        self.root = self.project / "trip"
        self.root.mkdir()
        self.path = self.root / "view.jpg"
        Image.linear_gradient("L").resize((480, 320)).save(self.path)
        self.native = {
            self.path: {
                "people": 2,
                "faces": 1,
                "text": ["LAGUNA VERDE"],
                "tags": ["lake", "sunset"],
            }
        }
        mock = patch.object(observations, "apple", return_value=self.native)
        mock.start()
        self.addCleanup(mock.stop)

    def stage(self, stage):
        automatic.create(self.root, self.project, stage=stage, only="capsule")
        return next((self.project / ".hikes").glob("auto-*"))

    def test_capsule_and_render_binding(self):
        folder = self.stage("plan")
        self.assertFalse((folder / "albums").exists())
        info = read(folder / "intelligence.json")["sources"]["view.jpg"]
        self.assertEqual(info["max_people"], 2)
        self.assertEqual(info["scene_mood"], "quiet")
        edits = {
            "view.jpg": {
                "people": ["Hiker"],
                "place": "Laguna Verde",
                "note": "</script><script>bad()</script>",
                "caption": "=test",
            }
        }
        save(folder / "memories.json", edits)
        self.stage("review")
        with ZipFile(folder / "Time Capsule.zip") as z:
            self.assertNotIn(self.path.name, z.namelist())
            self.assertNotIn(str(self.root).encode(), z.read("index.html"))
            self.assertNotIn(b"<script>bad()", z.read("index.html"))
            self.assertIn(b"'=test", z.read("media_intelligence_manifest.csv"))
            self.assertIn(b"Hiker", z.read("people_index.csv"))
            self.assertIn(b"LAGUNA VERDE", z.read("place_index.csv"))
            rows = json.loads(z.read("search_index.json"))
            self.assertEqual(
                rows[0]["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest()
            )
            self.assertIn(rows[0]["preview"], z.namelist())
            for line in z.read("SHA256SUMS").decode().splitlines():
                sha, name = line.split("  ", 1)
                self.assertEqual(sha, hashlib.sha256(z.read(name)).hexdigest())
        save(folder / "memories.json", {})
        with self.assertRaisesRegex(ValueError, "changed draft"):
            self.stage("deliver")
        self.stage("review")
        self.stage("deliver")
        self.assertEqual(
            [p.name for p in (self.root / "MemoryCurator Output/Edition 01").iterdir()],
            ["Time Capsule.zip"],
        )

    def test_transcripts_for_sources_without_usable_shots(self):
        report = {"sources": {"v.mp4": {"kind": "video", "status": "candidate"}}}
        data = {
            "sources": {"v.mp4": {"day": "Day 3", "segments": [[0, 2, "walking home"]]}}
        }
        with ZipFile(
            build(self.root, self.project, report, data, {"sources": {}})
        ) as z:
            self.assertIn(b"walking home", z.read("index.html"))
            self.assertIn(b"Day 3", z.read("trip_memory_book.md"))

    def test_configured_phases_respect_disabled_modules(self):
        config = {"inventory": {"input_dir": "trip"}}
        for phase in ("media-intelligence", "time-capsule"):
            definition = PHASES_BY_COMMAND[phase]
            self.assertFalse(run_memory_phase(config, self.project, definition)[0])
            self.assertTrue(run_memory_phase(config, self.project, definition, True)[0])
        self.assertEqual(len(list(self.project.rglob("Time Capsule.zip"))), 1)

    def test_new_scopes(self):
        for scope in ["capsule", "timeline"]:
            self.assertEqual(
                cli.build_parser().parse_args(["create", "--only", scope]).only, scope
            )

    def test_timeline_order_and_coverage(self):
        data = {"sources": {}, "moments": {}}
        for i, name in enumerate(["z", "a"]):
            data["sources"][name] = {
                "day": str(i),
                "key": name,
                "duration": 30,
                "silent": True,
            }
            for start in (0, 10):
                data["moments"][f"{name}{start}"] = {
                    "start": start,
                    "end": start + 3,
                    "file": name,
                    "day": str(i),
                    "documentary_rank": start / 20,
                    "text": "view",
                }
        edit = trip.propose(data)
        self.assertEqual([x["id"] for x in edit["timeline"]], ["z10", "a10"])
        path = self.project / "timeline/edit.json"
        save(path, edit)
        trip.validate(self.project, data)
        edit["timeline"].reverse()
        save(path, edit)
        with self.assertRaisesRegex(ValueError, "capture order"):
            trip.validate(self.project, data)
        edit["timeline"].pop()
        save(path, edit)
        with self.assertRaisesRegex(ValueError, "omits a day"):
            trip.validate(self.project, data)
