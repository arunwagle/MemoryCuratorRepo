import unittest

from memory_curator_engine.studio.story_review import compare


class Editorial(unittest.TestCase):
    def test_cited_repairs(self):
        data = {
            "sources": {"clip": {}},
            "moments": {
                str(n): {
                    "file": "clip",
                    "day": "Day 1",
                    "key": "src",
                    "start": n,
                    "end": n + 1,
                }
                for n in range(9)
            },
        }
        signals = {
            str(n): {"scene": n, "people": n == 3, "vista": n == 7} for n in range(9)
        }
        options = [{"beats": ["0", "1", "2"]}, {"beats": ["0", "3", "7"]}]
        report = compare(data, options, signals)
        self.assertEqual(report["recommended"], 1)
        first = report["alternatives"][0]
        self.assertEqual(first["capture_coverage"], 1)
        self.assertIn(
            {"reason": "consider_arrival", "day": "Day 1", "beat": "7"},
            first["findings"],
        )
        self.assertEqual(
            report, compare(data, options, dict(reversed(list(signals.items()))))
        )
        self.assertTrue(report["review_required"])


class Audio(unittest.TestCase):
    def test_multilingual_contact(self):
        from memory_curator_engine.studio.listening import screen

        def check(words):
            return [
                r["flags"]
                for r in screen(
                    [{"start": i, "end": i + 1, "text": w} for i, w in enumerate(words)]
                )
            ]

        self.assertEqual(
            check(["home", "one", "dos", "3", "चार", "5", "six", "seven", "hiking"]),
            [[]] + [["personal"]] * 7 + [[]],
        )
        self.assertEqual(check(["número", "de", "pasaporte"]), [["sensitive"]] * 3)
        self.assertEqual(check(["hello", "one", "two", "three"]), [[]] * 4)

    def test_speaker_boundaries(self):
        from types import SimpleNamespace as Row

        from memory_curator_engine.studio.speech import SpeakerTurn, partition

        s = Row(
            start=0,
            end=3,
            text="hola hi",
            words=[Row(start=0, end=1, word="hola"), Row(start=1, end=3, word=" hi")],
        )
        turns = [SpeakerTurn(0, 1, 1), SpeakerTurn(1, 3, 2)]
        self.assertEqual([p[3] for p in partition(s, turns)], [1, 2])
        turns.append(SpeakerTurn(0.8, 1.2, 3))
        self.assertEqual(partition(s, turns), [(0, 3, "hola hi", None, True)])


class Governance(unittest.TestCase):
    def test_nested_limit(self):
        from unittest.mock import patch

        from memory_curator_engine.studio import guard
        from memory_curator_engine.studio.storage import Hold

        with (
            patch.object(guard.time, "monotonic", side_effect=[1, 2, 5]),
            guard.deadline(4),
            guard.deadline(99),
            self.assertRaisesRegex(Hold, "stage_deadline"),
        ):
            guard.checkpoint()
        guard.checkpoint()

    def test_transient_links_are_never_followed(self):
        import tempfile
        from pathlib import Path

        from memory_curator_engine.studio import guard
        from memory_curator_engine.studio.storage import Hold

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "work"
            work.mkdir()
            scratch = work / ".render-active"
            scratch.mkdir()
            external = root / "external"
            external.write_bytes(bytes(1200000))
            lock = scratch / "lock"
            lock.symlink_to(external)
            self.assertEqual(guard.usage(work, temporary=scratch), 0)
            with self.assertRaisesRegex(Hold, "unsafe_plan_link"):
                guard.usage(work)
            (work / "saved").symlink_to(external)
            with self.assertRaisesRegex(Hold, "unsafe_plan_link"):
                guard.usage(work, temporary=scratch)

    def test_workspace_growth(self):
        import tempfile
        from pathlib import Path

        from memory_curator_engine.studio import guard
        from memory_curator_engine.studio.storage import Hold

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "input").write_bytes(bytes(1100000))
            with self.assertRaisesRegex(Hold, "storage_budget"), guard.scratch(root, 1):
                (root / "tmp").write_bytes(bytes(1050000))
                guard.checkpoint(storage=True)
            with guard.scratch(root, 1):
                guard.checkpoint(storage=True)


class Memory(unittest.TestCase):
    def test_private_projection(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from uuid import uuid4

        from memory_curator_engine.studio.memory import projections, recommendations

        store = Mock(tenant=uuid4())
        catalog = {
            "assets": {"hidden.jpg": {"status": "candidate", "sha256": "1" * 64}}
        }
        raw = {"hidden.jpg": {"tags": ["forest", "secret"], "text": "never index this"}}
        rows = projections(
            store.tenant, catalog, raw, {"1" * 64: [{"text": "private"}]}
        )
        key = next(iter(rows))
        snapshot, content, vector = rows[key]
        self.assertEqual((content, vector), ("forest dialogue", [1, 0, 1]))
        note = SimpleNamespace(asset=key, snapshot=snapshot, content=content)
        store.search.return_value = [note]
        self.assertEqual(
            recommendations(store, uuid4(), "timeline", catalog, rows, {"dialogue": 1}),
            [{"source_sha256": "1" * 64, "roles": ["dialogue"]}],
        )
        note.snapshot = "stale"
        self.assertEqual(
            recommendations(store, uuid4(), "timeline", catalog, rows, {"dialogue": 1}),
            [],
        )
