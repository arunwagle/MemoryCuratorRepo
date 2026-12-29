import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

import numpy as np

from memory_curator_engine.studio import (
    contracts,
    critics,
    listening,
    policy,
    speech_review,
    story_review,
)
from memory_curator_engine.studio.storage import Hold, digest
from memory_curator_engine.workers.production import retryable


class Controls(unittest.TestCase):
    def test_profiles_and_grants(self):
        store = Mock()
        store.latest.return_value = None
        profile = {
            "version": policy.VERSION,
            "effective": dict(policy.DEFAULT, audience="family"),
        }
        scope = {
            "stage": "bound",
            "payload": {"controls": digest(profile), "products": ["reels", "capsule"]},
        }
        op = uuid4()
        grant = policy.authorize(store, op, "prepare", "reels", scope, profile)
        self.assertFalse(grant["network"] or grant["publication"])
        self.assertEqual(grant["limits"]["reel_revisions"], 7)
        self.assertEqual(grant["limits"]["revisions"], 3)
        for stage, product in [
            ("publish", "reels"),
            ("deliver", "capsule"),
            ("plan", "timeline"),
        ]:
            with self.assertRaises(Hold):
                policy.authorize(store, op, stage, product, scope, profile)
        profile["effective"]["people"] = 2
        with self.assertRaises(Hold):
            policy.authorize(store, op, "prepare", "reels", scope, profile)
        store.append.assert_called_once()
        profile["effective"] = dict(policy.DEFAULT, audience="family")
        for previous in (5, 6):
            grant["limits"]["reel_revisions"] = previous
            store.latest.return_value = {"payload": grant}
            self.assertEqual(
                policy.authorize(store, op, "prepare", "reels", scope, profile), grant
            )
        grant["limits"].pop("reel_revisions")
        store.latest.return_value = {"payload": grant}
        self.assertEqual(
            policy.authorize(store, op, "prepare", "reels", scope, profile), grant
        )

    def test_limits(self):
        child = policy.Limits().restrict(seconds=50, workers=1)
        for data in (
            {"workers": 2},
            {"seconds": 51},
            {"tokens": 1},
            {"nano_usd": 1},
            {"workers": True},
            {"revisions": -1},
        ):
            with self.assertRaises(Hold):
                child.restrict(**data)
        for value in (
            {"publish": 1},
            {"people": True},
            {"landscape": 3},
            {"audience": "public"},
        ):
            with self.assertRaises(Hold):
                policy.validate(value)

    def test_replay(self):
        store = Mock()
        store.latest.return_value = None
        result = {"reels": "ok", "timeline": "held"}
        self.assertFalse(list(retryable(store, 1, "prepare", result)))
        store.latest.return_value = {"stage": "requested"}
        self.assertEqual(list(retryable(store, 1, "prepare", result)), ["timeline"])
        self.assertFalse(list(retryable(store, 1, "deliver", result)))

    def test_language(self):
        self.assertEqual(listening.languages("Hello vamos यहाँ"), ["en", "es", "hi"])
        for line in ("पासवर्ड", "contra\u200bseña", "my home address"):
            self.assertIn("sensitive", listening.labels(line))
        for line in ("mierda", "SHIT", "मादरचोद"):
            self.assertIn("profanity", listening.labels(line))
        self.assertFalse(listening.labels("computadora"))
        self.assertIn("personal", listening.labels("123 456 7890"))

    def test_voice(self):
        x = np.sin(np.arange(16000) * 2 * np.pi * 300 / 16000)
        self.assertEqual(
            list(
                listening.speaker_hints(
                    np.concatenate([x, x, x * 0]),
                    [{"start": i, "end": i + 1} for i in range(3)],
                )
            ),
            ["voice-1", "voice-1", "unknown"],
        )

    def test_reviewed_voice(self):
        row = {"duration": 2, "source": "a", "offset": 0, "pcm": "b"}
        evidence = {"schema": 1, "rows": {digest(row): row}}
        span = [0, 1, "hello", "en", "speaker-1"]
        decisions = {
            "schema": 1,
            "reviewer": "editor",
            "evidence": digest(evidence),
            "excerpts": {digest(row): [span]},
        }
        self.assertEqual(
            speech_review.compile_review(evidence, decisions)["assets"]["a"][0][
                "speaker"
            ],
            "speaker-1",
        )
        span[-1] = "person name"
        with self.assertRaises(Hold):
            speech_review.compile_review(evidence, decisions)

    def test_dialogue(self):
        source = {"segments": [[0, 1, "credit"], [1, 2, "card"]]}
        shot = {"layers": [["a", 0, 2]], "at": 0, "frames": 60}
        self.enterContext(
            patch.object(contracts, "load", return_value={"sources": {"a": source}})
        )
        self.enterContext(
            patch.object(critics, "sequences", return_value=[([shot], None)])
        )

        def inspect(kind):
            return listening.dialogue_checks(
                Path("."),
                "timeline",
                {"Timeline.mp4": {"spans": [{"kind": kind, "end_ms": 2000}]}},
            )

        self.assertEqual(inspect("sensitive"), 2)
        with self.assertRaisesRegex(Hold, "sensitive_dialogue"):
            inspect("clear")
        source["reviewed_speakers"] = ["speaker-1", "speaker-2"]
        with self.assertRaisesRegex(Hold, "speaker_mismatch"):
            inspect("clear")
        shot["camera_end"] = 0.6
        with self.assertRaisesRegex(Hold, "interrupted_dialogue"):
            inspect("sensitive")

    def test_grounding(self):
        data = {
            "moments": {k: {"day": k, "key": k, "start": 0, "end": 2} for k in "ab"}
        }
        review = story_review.compare(
            data, [{"beats": ["a"]}, {"beats": ["a", "b"]}], {}
        )
        self.assertEqual(review["recommended"], 1)
        for ids in (["missing"], ["a", "a"]):
            with self.assertRaises(Hold):
                story_review.compare(data, [{"beats": ids}], {})
        shot = {"layers": [["a", 0, 2]], "frames": 60, "subs": [[0, 1, "मेरा"]]}
        data["sources"] = {"a": {"segments": [[0, 1, "मेरा घर"]]}}
        with patch.object(critics, "sequences", return_value=[([shot], None)]):
            self.assertEqual(story_review.check_quotes(".", data, "timeline"), 1)
            for wrong in ([0, 1, "मरा"], [0, 2, "मेरा"]):
                shot["subs"] = [wrong]
                with self.assertRaises(Hold):
                    story_review.check_quotes(".", data, "timeline")

    def test_caption_privacy(self):
        shot = {"layers": [["a", 0, 2]], "frames": 60, "subs": [[0, 1, "mierda"]]}
        data = {"sources": {"a": {"segments": [[0, 1, "mierda"]]}}}
        with patch.object(critics, "sequences", return_value=[([shot], None)]):
            with self.assertRaisesRegex(Hold, "sensitive_caption"):
                story_review.check_quotes(".", data, "timeline", "family")
            self.assertEqual(story_review.check_quotes(".", data, "timeline"), 1)

    def test_omitted_evidence(self):
        data = {
            "moments": {k: {"day": "D1", "key": k, "start": 0, "end": 2} for k in "ab"}
        }
        review = story_review.compare(data, [{"beats": ["a"]}], {"b": {"vista": True}})
        self.assertEqual(
            review["alternatives"][0]["findings"],
            [{"reason": "consider_landscape", "beat": "b", "day": "D1"}],
        )

    def test_audio_gap(self):
        from memory_curator_engine.studio.audio import inspect_mix

        frame = Mock(pts=0, time_base=1 / 16000, sample_rate=16000, samples=16000)
        frame.to_ndarray.return_value = np.zeros(16000)
        gap = Mock(pts=17000, time_base=1 / 16000, sample_rate=16000, samples=16000)
        module = MagicMock()
        with patch.dict("sys.modules", {"av": module}):
            op = module.open
            container = op.return_value.__enter__.return_value
            container.streams.audio = [1]
            container.decode.return_value = [frame, gap]
            with self.assertRaisesRegex(Hold, "audio_discontinuity"):
                inspect_mix("unused")

    def test_context_does_not_expand_isolated_private_phrase(self):
        result = listening.screen(
            [
                {"text": "hello", "start": 0, "end": 1},
                {"text": "555 0100", "start": 1, "end": 2},
            ]
        )
        self.assertEqual([r["flags"] for r in result], [[], ["personal"]])

    def test_onset_alignment(self):
        import tempfile
        import wave

        from memory_curator_engine.studio.dynamics import align

        with tempfile.TemporaryDirectory() as tmp:
            name = tmp + "/pulse.wav"
            samples = np.zeros(5 * 8000, dtype="<i2")
            for i in (1, 2, 3):
                samples[i * 8000 + 1600 : i * 8000 + 1760] = 10000
            with wave.open(name, "wb") as track:
                track.setparams((1, 2, 8000, 0, "NONE", ""))
                track.writeframes(samples.tobytes())
            self.assertEqual(align(name, 4, [1, 2, 3]), 0.2)
            self.assertEqual(align(name, 5, [1]), 0)

    def test_fragmented_number(self):
        rows = [
            {"start": i, "end": i + 1, "text": s}
            for i, s in enumerate(("12", "345", "67", "80"))
        ]
        self.assertTrue(all("personal" in v["flags"] for v in listening.screen(rows)))
        for word in ("código de acceso", "मोबाइल नंबर", "verification code"):
            self.assertIn("sensitive", listening.labels(word))

    def test_unheard_speech_and_turns(self):
        x = np.sin(np.arange(24000) * 2 * np.pi * 300 / 16000)
        windows = [[0, 3]]
        turns = listening.voice_regions(np.concatenate([x, x * 0]), windows)
        self.assertEqual([r["voice"] for r in turns], ["voice-1", "unknown"])
        self.assertEqual(
            list(listening.gaps(windows, [{"start": 0.5, "end": 2}])),
            [[0, 0.5], [2, 3]],
        )

    def test_waveform_verification(self):
        from memory_curator_engine.studio.dialogue import similarity

        r = np.random.default_rng(10)
        speech = r.normal(size=8000)
        self.assertGreater(
            similarity(speech, np.roll(speech, 55) * 0.7 + r.normal(size=8000) * 0.2),
            0.8,
        )
        self.assertLess(similarity(speech, r.normal(size=8000)), 0.2)
        self.assertEqual(similarity(speech, speech * 0), 0)

    def test_master_clock(self):
        import tempfile

        from memory_curator_engine.discovery.pilot import master_filter

        with tempfile.TemporaryDirectory() as root:
            raw = Path(root) / "mix.raw"
            raw.write_bytes(np.ones(48000 * 8, dtype="<f4").tobytes())
            self.assertTrue(master_filter(raw).endswith("asettb=1/48000,asetpts=N"))

    def test_only_confirmed_lens_warnings(self):
        from memory_curator_engine.studio.visual_review import verify

        scan = {
            "findings": [
                {
                    "frame": 203,
                    "reason": "possible lens obstruction",
                    "score": 0.42,
                    "consecutive_frames": 19,
                }
            ]
        }
        decision = {
            "sha256": "a",
            "frames": {"203": "A person in a warm jacket walks in front of the group."},
        }
        verify(scan, decision, "a")
        with self.assertRaises(Hold):
            verify(scan, decision, "b")
        with self.assertRaises(Hold):
            verify(scan, {"sha256": "a", "frames": {}}, "a")
        scan["findings"].append({"frame": 402, "reason": "black borders"})
        with self.assertRaisesRegex(Hold, "visual_repair_required"):
            verify(scan, decision, "a")

    def test_visual_checkpoint(self):
        from contextlib import nullcontext
        from tempfile import TemporaryDirectory

        from memory_curator_engine import editorial
        from memory_curator_engine.discovery.index import fingerprint
        from memory_curator_engine.studio.visual_review import restore

        with TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            prior = work / ".hikes" / "sample"
            current = work / "new" / "sample"
            previous, key = uuid4(), uuid4()
            studio = Mock()
            studio.workspace.return_value = nullcontext(work)
            studio.store.latest.return_value = {
                "stage": "requested",
                "payload": {
                    k: "expected"
                    for k in (
                        "parent",
                        "workspace",
                        "source",
                        "catalog",
                        "direction_hash",
                    )
                },
            }
            for folder in (prior, current):
                (folder / "timeline").mkdir(parents=True)
                contracts.write(folder / "render-plan.json", {"catalog": "grounded"})
            movie = prior / "timeline/reel.mp4"
            movie.write_bytes(b"test media")
            scan = prior / "timeline/sanitation/scan.json"
            scan.parent.mkdir()
            contracts.write(
                scan,
                {
                    "priority": 1,
                    "findings": [
                        {
                            "frame": 1,
                            "reason": "possible lens obstruction",
                            "score": 0.47,
                            "consecutive_frames": 20,
                        }
                    ],
                },
            )
            editorial.record_review(prior, {"Timeline.mp4": movie})
            contracts.write(
                current / "lens-review.json",
                {
                    "operation": previous.hex,
                    "editor": "test",
                    "files": {
                        "timeline/reel.mp4": {
                            "sha256": fingerprint(movie),
                            "scan": fingerprint(scan),
                            "frames": {"1": "Jacket in the foreground of the frame."},
                        }
                    },
                },
            )
            restore(studio, key, "timeline", current)
            self.assertEqual(
                editorial.reviewed_files(current)["Timeline.mp4"].read_bytes(),
                movie.read_bytes(),
            )
            movie.write_bytes(b"different")
            with self.assertRaisesRegex(Hold, "derivative_changed"):
                restore(studio, key, "timeline", current)

    def test_muted_derivative_cannot_lose_picture_review(self):
        from tempfile import TemporaryDirectory

        from memory_curator_engine.discovery.index import fingerprint
        from memory_curator_engine.studio.assess import visual

        with (
            TemporaryDirectory() as tmp,
            patch.dict("sys.modules", {"av": MagicMock()}),
        ):
            root = Path(tmp).resolve()
            folder = root / "cut"
            folder.mkdir()
            path = folder / "original.mp4"
            path.write_bytes(b"source")
            contracts.write(folder / "direction.json", {})
            contracts.write(
                folder / "review-draft.json",
                {
                    "files": {
                        "edition.mp4": {"path": path.name, "sha256": fingerprint(path)}
                    }
                },
            )
            with self.assertRaisesRegex(Hold, "missing_visual_evidence"):
                visual(folder, {"edition.mp4": root / "muted.mp4"})
            (folder / "sanitation").mkdir()
            contracts.write(folder / "sanitation/scan.json", {"priority": 1})
            with self.assertRaisesRegex(Hold, "visual_review_required"):
                visual(folder, {"edition.mp4": root / "muted.mp4"})
