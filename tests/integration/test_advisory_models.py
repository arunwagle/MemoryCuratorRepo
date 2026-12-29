import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

from memory_curator_engine.operations.postgres_identity import Hold
from memory_curator_engine.studio import offline_review, semantic, voices


class AdvisoryTests(unittest.TestCase):
    def test_model_preference_and_fallback(self):
        with (
            TemporaryDirectory() as temporary,
            patch.object(Path, "home", return_value=Path(temporary)),
            patch.object(offline_review, "LocalSpeech") as local,
        ):
            for name in ("small", "tiny"):
                (
                    Path(temporary)
                    / f".cache/huggingface/hub/models--Systran--faster-whisper-{name}/snapshots/test"
                ).mkdir(parents=True)
            local.side_effect = [Hold("speech_inventory_mismatch"), "fallback"]
            self.assertEqual(offline_review.cached_model(), "fallback")
            self.assertEqual(
                [c.args[1] for c in local.call_args_list],
                [offline_review.SMALL, offline_review.TINY],
            )

    def test_missing_or_changed_speaker_model(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "model"
            self.assertIsNone(voices.load(path))
            path.write_bytes(b"changed")
            with self.assertRaises(Hold):
                voices.load(path)

    def test_uncertain_speaker(self):
        blocks = [{"start": i, "end": i + 1} for i in range(5)]
        x, y = np.eye(2)
        with patch.object(
            voices, "embedding", side_effect=[x, y, (x + y) / np.sqrt(2), None, x]
        ):
            self.assertEqual(
                list(voices.group(object(), np.zeros(80000), blocks)),
                ["voice-1", "voice-2", "unknown", "unknown", "voice-1"],
            )
        self.assertIsNone(voices.embedding(None, np.zeros(16000)))

    def test_semantic_gaps(self):
        vectors = np.array([[1.0, 0], [1.0, 0], [0, 1.0]])
        result = semantic.critique(
            ["a", "b", "c"], vectors, ["a", "b"], ["lake", "lake", "people"]
        )
        self.assertEqual(result["adjacent_repeats"], ["b"])
        self.assertEqual(result["consider"], [{"beat": "c", "theme_hint": "people"}])
        with self.assertRaises(ValueError):
            semantic.critique(["a"], vectors, ["missing"], [])
        with self.assertRaises(ValueError):
            semantic.unit(np.zeros((1, 512)))


class ChapterReviewTests(unittest.TestCase):
    def test_complete_hash_bound_day_review(self):
        from memory_curator_engine.studio.contracts import reviewed_chapters

        source = {
            "product": "timeline",
            "revision": "rev",
            "moments": {
                "a": {"key": "first", "day": "Sequence", "start": 1},
                "b": {"key": "first", "day": "Sequence", "start": 9},
                "c": {"key": "travel", "day": "Arrival", "start": 0},
            },
        }
        review = {
            "catalog": "rev",
            "editor": "editor-v1",
            "basis": "Clock correction",
            "days": {"first": 1, "travel": None},
        }
        adjusted = reviewed_chapters(source, review)
        self.assertEqual(
            adjusted["moments"],
            {k: dict(source["moments"][k], day="Day 1") for k in ("a", "b")},
        )
        self.assertEqual(source["moments"]["a"]["day"], "Sequence")
        for changes in [
            {"catalog": "old"},
            {"editor": " "},
            {"start": 0},
            {"days": {"first": 1}},
            {"days": {"first": True, "travel": None}},
            {"days": {"first": None, "travel": None}},
        ]:
            with self.assertRaises(Hold):
                reviewed_chapters(source, review | changes)

    def test_variable_frame_rate_tail_is_trimmed_before_catalog(self):
        from memory_curator_engine.selection import bound_previews

        sample = {"file": "clip", "start": 0, "end": 1.7067, "frame": {"time": 0.7}}
        data = {
            "sources": {"clip": {"duration": 1.7067}},
            "moments": {
                "keep": sample,
                "short": {**sample, "start": 1},
                "late": {**sample, "frame": {"time": 1.66}},
            },
        }
        for _ in range(2):
            bound_previews(data, {"clip": {"duration_seconds": 1.642}})
            self.assertEqual(data["sources"]["clip"]["duration"], 1.642)
            self.assertEqual(set(data["moments"]), {"keep"})
            self.assertEqual(data["moments"]["keep"]["end"], 1.642)

    def test_only_uncommitted_preview_overruns_can_resume(self):
        from contextlib import nullcontext
        from unittest.mock import Mock

        from memory_curator_engine.studio.contracts import write
        from memory_curator_engine.workers.production import retryable

        with TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            folder = work / ".hikes/auto-test"
            folder.mkdir(parents=True)
            studio = Mock()
            studio.workspace.side_effect = lambda *_: nullcontext(work)
            store = Mock()
            store.latest.return_value = None

            def retry():
                return list(
                    retryable(
                        store,
                        1,
                        "plan",
                        {"documentary": "held", "timeline": "ok"},
                        studio=studio,
                    )
                )

            self.assertEqual(retry(), [])
            write(folder / "brief.json", {})
            write(
                folder / "selection.json",
                {"sources": {"x": {"duration_seconds": 1.64}}},
            )
            write(
                folder / "knowledge.json",
                {"moments": {"m": {"file": "x", "end": 1.71}}},
            )
            self.assertEqual(retry(), ["documentary"])
            store.latest.side_effect = lambda _, stream: (
                {"payload": {}} if stream.startswith("hold-") else None
            )
            self.assertEqual(retry(), [])
            store.latest.side_effect = None
            write(folder / "evidence-catalog.json", {})
            self.assertEqual(retry(), [])

    def test_skipping_one_obstructed_preview_retains_other_moments(self):
        from memory_curator_engine.studio.direction import scenes

        with TemporaryDirectory() as tmp:
            sample = {
                "file": "x",
                "start": 0,
                "end": 8,
                "key": "abc",
                "day": "Day 1",
                "frame": {"quality": 1},
            }
            data = {
                "sources": {"x": {"day": "Day 1"}},
                "moments": {"bad": sample, "clean": {**sample, "start": 11, "end": 19}},
            }
            self.assertEqual(set(scenes(Path(tmp), data, {"bad"})), {"clean"})
            self.assertFalse(scenes(Path(tmp), data, {"x"}))

    def test_long_edits_share_inference_cap_without_false_neighbors(self):
        beats = [str(i) for i in range(720)]
        options = [{"beats": beats[i : i + 300]} for i in (0, 200, 400)]
        ids, samples = semantic.allocate(options, set(beats))
        self.assertEqual(len(set(ids)), 256)
        for option, (seq, pos) in zip(options, samples, strict=True):
            self.assertEqual(seq[0], option["beats"][0])
            self.assertEqual(seq[-1], option["beats"][-1])
            report = semantic.critique(
                ids,
                np.ones((256, 1)),
                seq,
                ["test"] * 256,
                positions=pos,
                full=set(option["beats"]),
            )
            self.assertEqual(report["repeat_count"], len(seq) // 2)
        with self.assertRaises(ValueError):
            semantic.allocate(options, set(beats) - {"10"})
