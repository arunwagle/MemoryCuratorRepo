"""Exercise real plan contracts without model calls, media or credentials."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from memory_curator_engine.operations.postgres_identity import Hold
from memory_curator_engine.studio import contracts
from memory_curator_engine.studio.assess import narrative
from memory_curator_engine.studio.coordinator import inventory
from memory_curator_engine.studio.production import render
from memory_curator_engine.studio.quality import DIMENSIONS, Evaluation, require_quality


class PrivateContracts(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / "timeline").mkdir()
        self.story = self.root / "story-proposal.json"
        contracts.write(
            self.root / "selection.json",
            {
                "sources": {
                    "clip": {
                        "sha256": "a" * 64,
                        "duration_seconds": 5,
                        "status": "candidate",
                    }
                }
            },
        )
        contracts.write(
            self.root / "knowledge.json",
            {
                "moments": {
                    str(i): {
                        "file": "clip",
                        "key": "a" * 64,
                        "start": i,
                        "end": i + 1,
                        "day": str(i),
                    }
                    for i in (1, 2)
                }
            },
        )
        contracts.write(
            self.root / "timeline/edit.json", {"timeline": [{"id": "1"}, {"id": "2"}]}
        )
        self.revision = contracts.plan(self.root, "timeline", "source")["revision"]

    def compile(self):
        return contracts.compile_plan(self.root, "timeline", "source", self.revision)

    def test_replay_and_first_cut(self):
        self.assertTrue(self.compile())
        with self.assertRaises(Hold):
            narrative(self.root, {"first_cut": True}, {})
        proposal = contracts.load(self.story)
        proposal.update(
            editor="synthetic",
            mode="reviewed",
            observations={"1": "first fixture", "2": "second fixture"},
        )
        contracts.write(self.story, proposal)
        self.assertFalse(self.compile())
        plan = self.root / "render-plan.json"
        before = plan.read_bytes()
        self.assertFalse(self.compile())
        self.assertEqual(before, plan.read_bytes())
        for change in (
            {"observations": {"1": "only one day"}},
            {"selected": 1},
            {"catalog": "other"},
            {"alternatives": [{"beats": ["unknown"], "rationale": "invalid"}]},
        ):
            contracts.write(self.story, {**proposal, **change})
            with self.assertRaises(Hold):
                self.compile()
            self.assertEqual(before, plan.read_bytes())

    def test_tamper_before_render(self):
        evidence = self.root / "knowledge.json"
        data = contracts.load(evidence)
        data["moments"]["1"]["end"] = 30
        contracts.write(evidence, data)
        with self.assertRaises(Hold):
            self.compile()
        (self.root / "external").symlink_to(self.story)
        with self.assertRaises(Hold):
            inventory(self.root)

    def test_binary_checks_need_evidence(self):
        checks = [
            Evaluation(d, "private-" + d + "-v1", "rev", None) for d in DIMENSIONS
        ]
        with self.assertRaises(Hold):
            require_quality("rev", checks)
        records = {d: {"inspected": 1} for d in DIMENSIONS}
        require_quality("rev", checks, measurements=records)
        records.pop("audio")
        with self.assertRaises(Hold):
            require_quality("rev", checks, measurements=records)

    def test_render_cannot_deliver_or_write_in_source(self):
        with self.assertRaises(Hold):
            render(self.root, self.root.parent / uuid4().hex, "deliver", "albums", 1)
        with self.assertRaises(Hold):
            render(self.root, self.root / "timeline", "review", "timeline", 1)

    def test_export_reconciles_rename_without_receipt_and_blocks_tamper(self):
        from types import SimpleNamespace

        from memory_curator_engine.discovery.index import fingerprint
        from memory_curator_engine.studio.edition import publish_private

        key = uuid4()
        source = self.root / "Originals"
        source.mkdir()
        path = self.root / "editions" / (key.hex + "-albums") / "Complete.pdf"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"verified synthetic")
        events = {
            "albums": {
                "stage": "delivered",
                "payload": {
                    "revision": "revision",
                    "files": {path.name: fingerprint(path)},
                },
            }
        }

        class Receipts:
            fail = True

            def latest(self, operation, product):
                return events.get(product)

            def append(self, operation, product, revision, stage, payload):
                if stage == "exported" and self.fail:
                    self.fail = False
                    raise OSError("simulated receipt interruption")
                events[product] = {"stage": stage, "payload": payload}

        studio = SimpleNamespace(root=self.root, source=source, store=Receipts())
        report = {
            "albums": {
                "state": "delivered",
                "revision": "revision",
                "files": {path.name: str(path)},
            }
        }
        with self.assertRaises(OSError):
            publish_private(studio, key, report)
        publish_private(studio, key, report)
        publish_private(studio, key, report)
        edition = source / "MemoryCurator Output" / "Edition 01"
        self.assertEqual(list(edition.parent.iterdir()), [edition])
        delivered = edition / path.name
        self.assertEqual(delivered.read_bytes(), path.read_bytes())
        delivered.write_bytes(b"modified")
        with self.assertRaises(Hold):
            publish_private(studio, key, report)
        self.assertEqual(delivered.read_bytes(), b"modified")
        delivered.unlink()
        edition.rmdir()
        with self.assertRaises(Hold):
            publish_private(studio, key, report)
