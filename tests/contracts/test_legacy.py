"""C04–C05. Exercise the configured pipeline and named workspaces."""

import csv
from unittest.mock import patch

import yaml

from memory_curator_engine import automatic
from memory_curator_engine.common.phases import PHASES

from .compare import hashes, read
from .fixtures import make_video
from .harness import LocalCase


class LegacyContracts(LocalCase):
    def test_all_phases_and_reset(self):
        make_video(self.trip)
        originals = hashes(self.trip)
        # The legacy selected-timeline and reel defaults use the rafting set.
        config = self.project / "fixture.yaml"
        sets = {
            name: {
                "enabled": True,
                "input_dir": self.trip.name,
                "output_csv": f"MemoryCurator/{name}.csv",
            }
            for name in ("rafting", "second")
        }
        prefix = ("--config", config)
        config.write_text(yaml.safe_dump({"inventory": {"media_sets": sets}}))
        log = self.invoke(
            *prefix,
            "run-all",
            "--set",
            "rafting",
            "--set",
            "second",
            "--skip",
            "02,03,04,05,06",
            "--skip",
            "07,08,09,10,11",
        )
        self.assertEqual(log.count("skipped phase"), 10)
        for name in sets:
            self.assertIn(f"[{name}] Wrote 2 media rows", log)
        del sets["second"]
        config.write_text(yaml.safe_dump({"inventory": {"media_sets": sets}}))
        self.assertIn("Skipped", self.invoke(*prefix, "media-intelligence"))
        log = self.invoke(*prefix, "run-all", "--include-disabled")
        labels = ["rafting", *[phase.command for phase in PHASES[1:]]]
        self.assertEqual(len(labels), 11)
        offsets = [log.index(f"[{name}]") for name in labels]
        self.assertEqual(offsets, sorted(offsets))
        work = self.project / "MemoryCurator"
        with (work / "rafting.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertCountEqual(
            [row["relative_path"] for row in rows],
            [f"{self.trip.name}/{name}" for name in originals],
        )
        self.assertTrue(all(row["file_type"] for row in rows))
        self.assertTrue(list(work.rglob("keeper_manifest.csv")))
        self.assertTrue(list(work.rglob("Time Capsule.zip")))
        self.assertFalse((self.trip / "MemoryCurator Output").exists())
        before = hashes(work)
        self.assertIn("dry run", self.invoke(*prefix, "reset"))
        self.assertEqual(before, hashes(work))
        self.invoke(*prefix, "reset", "--execute")
        self.assertFalse((work / "rafting.csv").exists())
        self.assertEqual(hashes(self.trip), originals)

    def test_named_workspace_commands(self):
        self.assertIn(
            "reel_builder_phase.md",
            self.invoke("prompt-guide", "--phase", "reel-builder"),
        )
        self.invoke("album-builder", "--trip", "book", "--photos", self.trip)
        self.assertTrue((self.project / ".hikes/book/albums/book.json").exists())
        make_video(self.trip)
        with (
            patch(
                "memory_curator_engine.discovery.command.vision",
                return_value=automatic.basic,
            ),
            patch(
                "memory_curator_engine.discovery.command.speech",
                return_value=lambda *_: {"segments": [], "silent": True},
            ),
        ):
            self.invoke("discover-stories", "--trip", "board", "--input", self.trip)
        self.assertTrue(read(self.project / ".hikes/board/knowledge.json")["moments"])
        work = self.plan("reels")
        recipe = next(work.glob("reels/*/edit.json"))
        self.assertIn(
            "dry run",
            self.invoke("reel-builder", "--trip", work.name, "--recipe", recipe),
        )
        self.assertFalse((recipe.parent / "reel.mp4").exists())
        self.assertFalse((work / "documentaries.json").exists())
        film = self.plan("documentary")
        self.assertNotEqual(work, film)
        doc = read(film / "documentaries.json")
        self.invoke(
            "documentary-builder", "--trip", film.name, "--story", doc["selected"]
        )
        self.assertTrue(list(film.glob("documentaries/*/plan.json")))
