"""Content identity and final cut checks, independent of trip and camera."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from memory_curator_engine.studio.contracts import write
from memory_curator_engine.studio.exclusions import Exclusions, decisions
from memory_curator_engine.studio.storage import Hold, digest


class Ledger:
    def __init__(self):
        self.tenant = uuid4()
        self.data = []

    def latest(self, *args):
        return self.data[-1] if self.data else None

    def append(self, op, name, revision, stage, payload):
        self.data.append({"revision": revision, "payload": payload})


class ExclusionTests(unittest.TestCase):
    def setUp(self):
        self.sha = "d" * 64
        self.item = {
            "sha256": self.sha,
            "start_ms": 3000,
            "end_ms": 6000,
            "reason": "gear",
        }
        self.rules = Exclusions({digest(self.item): self.item})
        self.db = Ledger()
        self.assets = {self.sha: Path("/not/media")}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.data = {
            "sources": {
                "renamed.mov": {
                    "key": self.sha,
                    "duration": 12,
                    "frames": [{"time": 1}, {"time": 4}, {"time": 7}],
                }
            },
            "moments": {
                str(i): {
                    "file": "renamed.mov",
                    "key": self.sha,
                    "start": i,
                    "end": i + 3,
                }
                for i in (0, 3, 6)
            },
        }

    def test_half_open_range_keeps_both_sides(self):
        self.rules.filter(self.data)
        self.assertEqual(set(self.data["moments"]), {"0", "6"})
        self.assertEqual(
            [1, 7], [f["time"] for f in self.data["sources"]["renamed.mov"]["frames"]]
        )
        self.assertTrue(self.rules.overlaps(self.sha, 2, 3.001))
        self.assertFalse(self.rules.overlaps("a" * 64, 3, 5))

    def test_edited_shot_cannot_reintroduce_rejected_span(self):
        (self.root / "timeline").mkdir()
        write(self.root / "knowledge.json", self.data)
        for mid in ("0", "6", "3"):
            write(
                self.root / "timeline/edit.json",
                {
                    "title": "Journey",
                    "timeline": [{"id": mid, "direction": "Route"}],
                    "shots": {},
                },
            )
            if mid == "3":
                with self.assertRaisesRegex(Hold, "rejected_footage"):
                    self.rules.check(self.root, "timeline")
            else:
                self.rules.check(self.root, "timeline")

    def test_cross_product_enforcement(self):
        write(self.root / "knowledge.json", self.data)
        for product in ("timeline", "documentary", "reels"):
            with (
                patch(
                    "memory_curator_engine.studio.critics.sequences",
                    return_value=[
                        (
                            [
                                {
                                    "frames": 90,
                                    "layers": [
                                        ["renamed.mov", 0, 0.5],
                                        ["renamed.mov", 4, 0.5],
                                    ],
                                }
                            ],
                            [],
                        )
                    ],
                ),
                self.subTest(product=product),
            ):
                write(
                    self.root / "documentaries.json",
                    {"selected": "Story", "stories": [{"title": "Story"}]},
                )
                with self.assertRaisesRegex(Hold, "rejected_footage"):
                    self.rules.check(self.root, product)

    def test_archive_preview_cannot_reintroduce_rejected_frame(self):
        write(self.root / "knowledge.json", self.data)
        with self.assertRaisesRegex(Hold, "rejected_footage"):
            self.rules.check(self.root, "capsule")
        self.rules.filter(self.data)
        write(self.root / "knowledge.json", self.data)
        self.rules.check(self.root, "capsule")

    @patch("memory_curator_engine.studio.exclusions.duration_ms", return_value=12000)
    def test_idempotency_move_and_scoped_restore(self, _):
        for _ in range(2):
            result = decisions(self.db, self.assets, {"reject": [self.item]})
        self.assertEqual(len(self.db.data), 1)
        self.assertEqual(decisions(self.db, {self.sha: Path("/different")}), result)
        self.assertFalse(decisions(self.db, {}))
        with self.assertRaises(Hold):
            decisions(self.db, {}, {"restore": list(result)})
        self.assertFalse(decisions(self.db, self.assets, {"restore": list(result)}))
        self.assertEqual(len(self.db.data), 2)

    @patch("memory_curator_engine.studio.exclusions.duration_ms", return_value=12000)
    def test_batch_rejected_atomically(self, _):
        for bad in [
            {"start_ms": False},
            {"start_ms": -1},
            {"end_ms": 15000},
            {"reason": "publish"},
            {"sha256": "different"},
        ]:
            with self.assertRaises(Hold):
                decisions(
                    self.db, self.assets, {"reject": [self.item, self.item | bad]}
                )
        self.assertFalse(self.db.data)

    def test_bad_thumbnail_and_source_mismatch(self):
        self.data["moments"]["0"]["frame"] = {"time": 3.1}
        self.rules.filter(self.data)
        self.assertEqual(set(self.data["moments"]), {"6"})
        self.data["moments"]["6"]["key"] = "a" * 64
        with self.assertRaisesRegex(Hold, "source_changed"):
            self.rules.filter(self.data)

    def test_rejected_audio_from_another_interval(self):
        write(self.root / "knowledge.json", self.data)
        write(
            self.root / "documentaries.json",
            {"selected": "A", "stories": [{"title": "A"}]},
        )
        first = {"frames": 90, "layers": [["renamed.mov", 0, 0.5]]}
        last = {"frames": 90, "layers": [["renamed.mov", 6, 0.5]]}
        for audio in ({"carry_audio": True}, {"ambience": ["renamed.mov", 3]}):
            with (
                patch(
                    "memory_curator_engine.studio.critics.sequences",
                    return_value=[([first, last | audio], [])],
                ),
                self.assertRaisesRegex(Hold, "rejected_footage"),
            ):
                self.rules.check(self.root, "documentary")

    def test_tampered_record(self):
        with self.assertRaisesRegex(Hold, "stale_exclusions"):
            Exclusions({digest(self.item): self.item | {"start_ms": 2}})
