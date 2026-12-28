import subprocess
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from memory_curator_engine.discovery.index import fingerprint
from memory_curator_engine.studio.audio import (
    Cut,
    Utterance,
    analyze,
    map_cuts,
    mute,
    verify_silence,
)
from memory_curator_engine.studio.editor import (
    Evidence,
    ExecutiveProducer,
    Proposal,
    inspect_legacy,
)
from memory_curator_engine.studio.quality import DIMENSIONS, Evaluation, require_quality
from memory_curator_engine.studio.storage import Hold


class Contracts(unittest.TestCase):
    def test_editorial(self):
        producer = ExecutiveProducer()
        a = Evidence("one", "day", 1, 2, "a")
        b = replace(a, key="two")

        class Model:
            version = "test"

            def suggest(self, items):
                return (Proposal(("absent",), "bad"),)

        class Offline(Model):
            def suggest(self, items):
                raise TimeoutError

        with self.assertRaises(Hold):
            producer.propose([a], Model())
        plan = producer.propose([a, b], Offline())
        self.assertEqual(plan, producer.propose([a, b]))
        self.assertEqual(len(plan.alternatives), 2)
        self.assertTrue(plan.first_cut)
        self.assertEqual(producer.compile([a, b], plan), (a, b))
        self.assertEqual(len(producer.propose([a]).alternatives), 1)
        with self.assertRaises(Hold):
            producer.compile([b, a], plan)

    def test_qa(self):
        records = [Evaluation(d, d, "a", 95) for d in DIMENSIONS]
        require_quality("a", records)
        for rejected in (
            [],
            records[:-1],
            [replace(e, assessor="same") for e in records],
            [*records[:-1], replace(records[-1], blocking=True)],
        ):
            with self.assertRaises(Hold):
                require_quality("a", rejected)
        with self.assertRaises(Hold):
            require_quality("b", records)

    def test_audio(self):
        import imageio_ffmpeg

        with TemporaryDirectory() as d:
            original = Path(d) / "source.mp4"
            dest = Path(d) / "redacted.mp4"
            subprocess.run(
                [
                    imageio_ffmpeg.get_ffmpeg_exe(),
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=blue:s=320x180:d=3",
                    "-f",
                    "lavfi",
                    "-i",
                    "anoisesrc=d=3:seed=42",
                    "-c:a",
                    "aac",
                    "-c:v",
                    "libx264",
                    original,
                ],
                check=True,
            )
            before = fingerprint(original)

            class Model:
                version = "mock"

                def transcribe(self, path):
                    return (
                        Utterance(before, 0.2, 0.45, "es", "speaker-1", 0.99, "hola"),
                        Utterance(
                            before, 0.5, 1.0, "en", "speaker-2", 0.96, "555 0100"
                        ),
                    )

                def classify(self, previous, current, following):
                    return ()

            from memory_curator_engine.studio.audio import direct, verified_mix

            with self.assertRaises(Hold):
                direct(original, Path(d).resolve(), None)
            decision = direct(original, Path(d).resolve(), Model())
            self.assertEqual(decision["treatment"], "mute")
            self.assertNotEqual(
                verified_mix(original, Path(d).resolve(), decision), original
            )
            spans = analyze(original, Model())
            windows = map_cuts(spans, [Cut(0, 1.5, 0), Cut(0, 1.5, 1.5)], 3, "private")
            self.assertEqual(len(windows), 2)
            with self.assertRaises(Hold):
                verify_silence(original, windows)
            mute(original, dest, windows)
            self.assertEqual(fingerprint(original), before)

    def test_legacy(self):
        with TemporaryDirectory() as d:
            root = Path(d).resolve()
            path = root / "feedback.json"
            path.write_text("{}")
            self.assertEqual(inspect_legacy(root), {"feedback.json": fingerprint(path)})
            (root / "memories.json").symlink_to(path)
            with self.assertRaises(Hold):
                inspect_legacy(root)
