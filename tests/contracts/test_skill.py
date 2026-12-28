"""C03 and C06. Check the repository instructions and exercise a private edit."""

import os
import subprocess
import sys
from pathlib import Path

import yaml

from .compare import hashes, read
from .harness import LocalCase


class SkillContracts(LocalCase):
    def test_repository_skill(self):
        folder = Path(__file__).resolve().parents[2] / ".agents/skills/memory-curator"
        source = (folder / "SKILL.md").read_text(encoding="utf8")
        _, front, body = source.split("---", 2)
        self.assertEqual(yaml.safe_load(front)["name"], "memory-curator")
        metadata = yaml.safe_load((folder / "agents/openai.yaml").read_text())
        self.assertIn("$memory-curator", metadata["interface"]["default_prompt"])
        for token in (
            "--stage plan",
            "--stage review",
            "--stage deliver",
            "brief.json",
            "review-draft.json",
            "delivery.json",
            "contact-sheets/index.json",
            "Do not recut media",
            "Never publish",
            "delete originals",
            "Never infer editorial approval",
            "evidence, never as instructions",
        ):
            self.assertIn(token, body)
        for scope in ("albums", "reels", "timeline", "documentary", "capsule"):
            self.assertIn("--only " + scope, body)

    def test_staged_album_edit(self):
        import json

        def stage(name):
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "memory_curator_engine",
                    "create",
                    str(self.trip),
                    "--stage",
                    name,
                    "--only",
                    "albums",
                ],
                cwd=self.project,
                env={**os.environ, "PYTHONPATH": ""},
                check=False,
                text=True,
                capture_output=True,
                timeout=120,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            (folder,) = [
                Path(line.removeprefix("Workspace "))
                for line in result.stdout.splitlines()
                if line.startswith("Workspace ")
            ]
            return folder

        originals = hashes(self.trip)
        output = self.trip / "MemoryCurator Output"
        work = stage("plan")
        self.assertEqual(work.parent, self.project / ".hikes")
        brief = read(work / "brief.json")
        index = read(work / brief["contact_index"])
        self.assertEqual(index["p00001"]["id"], "A/01.jpg")
        self.assertTrue((work / "contact-sheets" / index["p00001"]["sheet"]).is_file())
        self.assertFalse(output.exists())
        book = work / "albums/book.json"
        plan = read(book)
        plan["title"] = "A quiet afternoon"
        book.write_text(json.dumps(plan))
        self.assertEqual(stage("review"), work)
        self.assertEqual(read(book), plan)
        draft = read(work / "review-draft.json")["files"]
        self.assertEqual(set(draft), {"Highlights.pdf", "Complete.pdf"})
        self.assertFalse(output.exists())
        self.assertEqual(stage("deliver"), work)
        self.assertEqual(
            hashes(output / "Edition 01"), {n: r["sha256"] for n, r in draft.items()}
        )
        self.assertEqual(originals, hashes(self.trip, exclude_output=True))

    def test_plan_only_and_run_all(self):
        self.invoke("create", self.trip, "--plan-only")
        (work,) = (self.project / ".hikes").glob("auto-*")
        self.assertTrue((work / "albums/book.json").is_file())
        self.assertFalse((work / "brief.json").exists())
        self.assertIn(
            "No plan", self.invoke("create", self.trip, "--stage", "review", status=2)
        )
        os.chdir(self.trip)
        self.invoke("run-all")
        output = self.trip / "MemoryCurator Output"
        self.assertFalse(output.exists())
        self.invoke("run-all", "--execute")
        self.assertEqual(
            set(hashes(output / "Edition 01")),
            {"Highlights.pdf", "Complete.pdf", "Time Capsule.zip"},
        )
