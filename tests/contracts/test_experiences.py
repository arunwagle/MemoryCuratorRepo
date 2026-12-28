"""R0 facts only. Synthetic pixels do not establish event recognition."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from memory_curator_engine.automatic import create

from .compare import differences, hashes, plan_facts, read
from .fixtures import BASELINE, make_collection


class ExperienceContracts(TestCase):
    def run_collection(self, case):
        with TemporaryDirectory() as temp:
            project = Path(temp).resolve()
            root = project / "Collection été"
            make_collection(root, case)
            originals = hashes(root)
            output = root / "MemoryCurator Output"

            def stage(name):
                log = StringIO()
                with redirect_stdout(log):
                    self.assertEqual(
                        create(root, project, stage=name, only="albums"), 0
                    )
                workspaces = [
                    Path(line.removeprefix("Workspace "))
                    for line in log.getvalue().splitlines()
                    if line.startswith("Workspace ")
                ]
                self.assertEqual(len(workspaces), 1)
                self.assertEqual(workspaces[0].parent, project / ".hikes")
                self.assertEqual(hashes(root, exclude_output=True), originals)
                return workspaces[0]

            workspace = stage("plan")
            self.assertFalse(output.exists())
            facts = plan_facts(workspace)
            self.assertEqual(
                set(read(workspace / "selection.json")["sources"]), set(originals)
            )
            index = read(workspace / "contact-sheets/index.json")
            self.assertCountEqual(
                [item["id"] for item in index.values()],
                [name for name, _ in case["captures"]],
            )
            book = read(workspace / "albums/book.json")
            dates = sorted({stamp[:10] for _, stamp in case["captures"]})
            self.assertEqual([ch["title"] for ch in book["complete"]], dates)
            self.assertEqual(stage("review"), workspace)
            self.assertFalse(output.exists())
            draft = read(workspace / "review-draft.json")["files"]
            self.assertEqual(set(draft), {"Highlights.pdf", "Complete.pdf"})
            self.assertEqual(stage("deliver"), workspace)
            edition = output / "Edition 01"
            self.assertEqual(Path(read(workspace / "delivery.json")["folder"]), edition)
            self.assertEqual(differences(case, facts, edition, draft), set())
            for name in draft:
                self.assertTrue((edition / name).read_bytes().startswith(b"%PDF-"))
            if len(case["captures"]) > 1:
                for change in (
                    {"captures": facts["captures"][::-1]},
                    {"captures": facts["captures"][:-1]},
                    {"scope": "reels"},
                ):
                    self.assertEqual(
                        differences(case, facts | change, edition, draft), set(change)
                    )
            # Corrupt only the disposable copy, never the reviewed artifact.
            (edition / "Highlights.pdf").write_bytes(b"partial")
            self.assertEqual(differences(case, facts, edition, draft), {"delivery"})
            return facts

    def test_repeatable_capture_order_and_album_delivery(self):
        cases = BASELINE["scenarios"]
        self.assertEqual(set(cases), {"H01", "W01", "V01", "B01", "U01"})
        # Keep this suite independent of platform-specific Vision and OCR results.
        with patch("memory_curator_engine.vision.observations.apple", return_value={}):
            for case_id, case in cases.items():
                with self.subTest(case_id=case_id):
                    first = self.run_collection(case)
                    self.assertEqual(first, self.run_collection(case))
