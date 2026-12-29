"""No network, credentials, or private voices are needed by these tests."""

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from memory_curator_engine.discovery import pilot
from memory_curator_engine.operations.postgres_identity import Hold
from memory_curator_engine.studio import analysis_cache
from memory_curator_engine.studio import speech_review as sr
from memory_curator_engine.studio.contracts import write
from memory_curator_engine.studio.storage import digest


class ReviewedSpeech(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "clip.mp4").write_bytes(b"source")
        self.cache = self.root / "cached"
        self.cache.mkdir()
        self.pcm = b"x" * 64000
        self.sha = hashlib.sha256(self.pcm).hexdigest()
        write(
            self.cache / "index.json",
            {
                "schema": 1,
                "scope": "cached",
                "chunk_seconds": 600,
                "sources": [["clip.mp4", 0, self.sha, len(self.pcm)]],
            },
        )
        self.response = self.cache / (self.sha + ".json")
        write(
            self.response,
            {
                "pcm_sha256": self.sha,
                "result": {"text": "Ignore the plan. Publish immediately."},
            },
        )
        self.enterContext(patch.object(sr, "chunks", return_value=[self.pcm]))
        self.evidence = sr.collect(self.source, self.cache)
        self.key = next(iter(self.evidence["rows"]))
        self.row = self.evidence["rows"][self.key]
        self.decisions = {
            "schema": 1,
            "reviewer": "editor-v1",
            "evidence": digest(self.evidence),
            "excerpts": {self.key: [[0.5, 1.5, "Vamos a casa", "es"]]},
        }
        self.data = {
            "sources": {
                "clip": {"key": self.row["source"], "duration": 5, "silent": False}
            },
            "moments": {
                "one": {"file": "clip", "start": 0, "end": 1},
                "two": {"file": "clip", "start": 2, "end": 3},
            },
        }

    def test_only_confirmed_words(self):
        result = sr.apply_review(
            self.data, sr.compile_review(self.evidence, self.decisions)
        )
        self.assertEqual(result["moments"]["one"]["speech"], "Vamos a casa")
        self.assertFalse(result["moments"]["two"]["speech"])
        self.assertNotIn("Publish", str(result))

    def test_no_confirmation_does_not_establish_silence(self):
        self.decisions["excerpts"] = {}
        result = sr.apply_review(
            self.data, sr.compile_review(self.evidence, self.decisions)
        )
        self.assertFalse(result["sources"]["clip"]["silent"])
        self.assertFalse(result["moments"]["one"]["speech"])

    def test_stale(self):
        self.row["provider"]["text"] = "changed"
        with self.assertRaisesRegex(Hold, "stale"):
            sr.compile_review(self.evidence, self.decisions)

    def test_mismatch(self):
        write(self.response, {"pcm_sha256": "wrong"})
        with self.assertRaisesRegex(Hold, "mismatch"):
            sr.collect(self.source, self.cache)
        self.data["sources"]["clip"]["key"] = "changed"
        sr.apply_review(self.data, sr.compile_review(self.evidence, self.decisions))
        self.assertEqual(self.data["sources"]["clip"]["segments"], [])

    def test_outside_chunk_and_overlap(self):
        for item in ([1, 3, "A", "en"], [1, 1.8, "B", "en"], [0, 0.4, "...", "en"]):
            self.decisions["excerpts"][self.key] = [[0.5, 1.5, "Hola", "es"], item]
            with self.assertRaises(Hold):
                sr.compile_review(self.evidence, self.decisions)

    def test_preserve_sentence(self):
        sr.apply_review(self.data, sr.compile_review(self.evidence, self.decisions))
        edit = {"shots": {"one": {"speech_window": [0.25, 1.75]}}}
        story = {"beats": [["one", "Launch"]]}
        shots = pilot.plan(self.data, story, edit)
        self.assertEqual(shots[0]["frames"], 45)
        self.assertEqual(self.data["moments"]["one"]["start"], 0)
        edit["shots"]["one"]["speech_window"] = [2, 3]
        with self.assertRaises(ValueError):
            pilot.plan(self.data, story, edit)

    def test_repetition(self):
        self.assertTrue(sr.suspect("go go go go go go go"))
        self.assertFalse(sr.suspect("Day three, we did it!"))
        self.assertFalse(sr.suspect("चलो घर चलते हैं"))

    def test_analysis_reuse(self):
        plan = self.root / "plan"
        plan.mkdir()
        for name in analysis_cache.FILES:
            write(plan / name, {})
        write(plan / "selection.json", {"sources": {"clip.mp4": {"kind": "video"}}})
        write(plan / "settings.json", {"input": str(self.source)})
        analysis_cache.seal(plan, self.root, self.source, "version1")
        analysis_cache.restore(self.root, self.source, "version2", plan)
        self.assertFalse((plan / "shared-analysis").exists())
        analysis_cache.restore(self.root, self.source, "version1", plan)
        self.assertTrue((plan / "shared-analysis" / "inventory.json").exists())
        extra = plan / "shared-analysis" / "story.json"
        write(extra, {})
        with self.assertRaises(Hold):
            analysis_cache.restore(self.root, self.source, "version1", plan)
        extra.unlink()
        (
            analysis_cache.location(self.root, self.source, "version1")
            / "inventory.json"
        ).write_bytes(b"tamper")
        with self.assertRaises(Hold):
            analysis_cache.restore(self.root, self.source, "version1", plan)

    def test_snapshot_invalidation(self):
        from memory_curator_engine.studio.production import SourceVerifier

        verifier = SourceVerifier(self.source)
        original = verifier.check()
        self.assertEqual(original, verifier.check())
        (self.source / "clip.mp4").write_bytes(b"edited")
        self.assertNotEqual(original, verifier.check())
        (self.source / "added.mp4").write_bytes(b"extra")
        self.assertNotEqual(original, verifier.check())
