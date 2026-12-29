"""Exercise private editorial tools using synthetic shot records, no private voices."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from memory_curator_engine.discovery import pilot
from memory_curator_engine.operations.postgres_identity import Hold
from memory_curator_engine.studio.contracts import load, write
from memory_curator_engine.studio.critics import review
from memory_curator_engine.studio.direction import direct, library, window
from memory_curator_engine.studio.editor import ExecutiveProducer


class LongForm(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.data = {"sources": {}, "moments": {}}
        for d in range(4):
            day = f"Day {d + 1}"
            for i in range(110):
                key = f"{d}-{i:03}"
                self.data["sources"][key] = {
                    "day": day,
                    "key": key,
                    "duration": 10,
                    "segments": [],
                }
                self.data["moments"][key] = {
                    "file": key,
                    "day": day,
                    "key": key,
                    "start": 0,
                    "end": 8,
                    "text": "Scene",
                    "frame": {},
                    "documentary_rank": i / 110,
                    "speech": "",
                }
        write(self.folder / "knowledge.json", self.data)
        (self.folder / "timeline").mkdir()
        self.path = self.folder / "timeline/edit.json"
        write(
            self.path, {"title": "Trip", "landscape": True, "shots": {}, "timeline": []}
        )

    def test_production_route(self):
        checks = ExecutiveProducer().direct(self.folder, "timeline", self.data)
        self.assertEqual(len(checks["chapter_changes"]), 3)
        self.assertTrue(860 <= checks["durations"][0] <= 900)
        self.assertEqual(checks["days"], 4)
        edit = load(self.path)
        self.assertEqual(sum(x["chapter_in"] for x in edit["shots"].values()), 4)
        self.assertTrue(
            all(x["silent"] for x in edit["shots"].values() if x["chapter_out"])
        )

    def test_review_preflight_checks_coverage_before_render(self):
        from memory_curator_engine.studio.audio import preflight_reviews

        direct(self.folder, "timeline")
        duration = review(self.folder, "timeline")["durations"][0]
        review_record = {
            "schema": 1,
            "method": "full-listen",
            "mix": "b" * 64,
            "spans": [
                {
                    "end_ms": round(duration * 1000) + 72,
                    "kind": "ambience",
                    "language": "zxx",
                }
            ],
        }

        def check(record):
            preflight_reviews(self.folder, "timeline", {"Timeline.mp4": record})

        check(review_record)
        for invalid in [
            None,
            {"mix": "a"},
            {"spans": [None]},
            {"schema": True},
            {"spans": [{"end_ms": 1000}]},
            {"spans": [{}, review_record["spans"][0]]},
        ]:
            with self.assertRaises(Hold):
                check(review_record | invalid if invalid else invalid)
        with self.assertRaises(Hold):
            preflight_reviews(self.folder, "timeline", {"other.mp4": review_record})

    @patch("memory_curator_engine.discovery.pilot.best_font", return_value="local.ttf")
    def test_timeline_signposts_each_day(self, _):
        direct(self.folder, "timeline")
        edit = load(self.path)
        self.assertEqual(edit["font"], "local.ttf")
        self.assertEqual(
            [
                edit["shots"][s["id"]]["heading"]
                for s in edit["timeline"]
                if edit["shots"][s["id"]]["chapter_in"]
            ],
            [[f"Day {i}"] for i in range(1, 5)],
        )

    def test_reject_open_chapter(self):
        direct(self.folder, "timeline")
        edit = load(self.path)
        next(x for x in edit["shots"].values() if x["chapter_out"])["silent"] = False
        write(self.path, edit)
        with self.assertRaisesRegex(Hold, "open_chapter_audio"):
            review(self.folder, "timeline")

    def test_camera_tail_leaves_picture_and_score_duration_unchanged(self):
        import numpy as np

        samples = np.ones((pilot.RATE, 2))
        pilot.chapter_envelope(samples, {"frames": 30, "camera_end": 0.75})
        self.assertTrue(np.all(samples[: pilot.RATE // 2] == 1))
        self.assertTrue(np.all(samples[3 * pilot.RATE // 4 :] == 0))
        self.assertTrue(0 < samples[round(pilot.RATE * 0.65), 0] < 1)
        for invalid in (True, -1, 2, float("nan")):
            with self.assertRaises(ValueError):
                pilot.camera_end({"frames": 30, "camera_end": invalid})

    def test_fade_must_start_after_the_last_word(self):
        direct(self.folder, "timeline")
        edit = load(self.path)
        mid = edit["timeline"][0]["id"]
        name = self.data["moments"][mid]["file"]
        self.data["sources"][name]["segments"] = [[1, 5, "A complete sentence."]]
        write(self.folder / "knowledge.json", self.data)
        direct(self.folder, "timeline")
        edit = load(self.path)
        self.assertIn(mid, edit["shots"])
        edit["shots"][mid]["camera_end"] = 5.1
        write(self.path, edit)
        with self.assertRaisesRegex(Hold, "interrupted_dialogue"):
            review(self.folder, "timeline")

    def test_short_cut_held(self):
        direct(self.folder, "timeline")
        edit = load(self.path)
        edit["timeline"] = edit["timeline"][:1]
        only = edit["shots"][edit["timeline"][0]["id"]]
        only.update(chapter_out=True, silent=True)
        write(self.path, edit)
        with self.assertRaisesRegex(Hold, "runtime_outside_profile"):
            review(self.folder, "timeline")

    def test_sparse_collection(self):
        self.assertIsNone(
            ExecutiveProducer().direct(self.folder, "timeline", {"sources": {}})
        )
        self.assertFalse((self.folder / "direction.json").exists())

    def prepare_reels(self):
        stories = []
        for i in range(8):
            mid = f"{i // 2}-{i:03}"
            title = f"Story {i}"
            stories.append(
                {"title": title, "day": f"Day {i // 2 + 1}", "beats": [[mid, title]]}
            )
            dest = self.folder / "reels" / f"{i:02}"
            dest.mkdir(parents=True)
            write(dest / "edit.json", {"title": title, "shots": {mid: {}}})
        write(self.folder / "stories.json", {"ranked": stories})
        direct(self.folder, "reels")

    def test_reel_diversity(self):
        self.prepare_reels()
        measured = review(self.folder, "reels")
        self.assertEqual(8, len(measured["durations"]))
        self.assertTrue(all(135 <= d <= 170 for d in measured["durations"]))
        self.assertEqual(measured["shots"], measured["distinct_sources"])

    def test_single_reel_preserves_the_other_recipes(self):
        from memory_curator_engine.studio.production import scope_reel

        self.prepare_reels()
        with self.assertRaisesRegex(Hold, "invalid_reel_scope"):
            scope_reel(self.folder, 99)
        self.assertEqual(scope_reel(self.folder, 3), {"number": 3, "day": "Day 2"})
        result = review(self.folder, "reels")
        self.assertEqual(result["days"], 1)
        self.assertEqual(len(result["durations"]), 1)
        self.assertEqual(len(list(self.folder.glob("reels/*/unselected.json"))), 7)
        (self.folder / "reel-scope.json").unlink()
        with self.assertRaisesRegex(Hold, "incomplete_story"):
            review(self.folder, "reels")

    def test_single_reel_rejects_extra_output_or_changed_day(self):
        from memory_curator_engine.studio.production import scope_reel

        self.prepare_reels()
        scope_reel(self.folder, 1)
        scope = self.folder / "reel-scope.json"
        write(scope, {"number": 1, "day": "Day 2"})
        with self.assertRaisesRegex(Hold, "incomplete_story"):
            review(self.folder, "reels")
        write(scope, {"number": 1, "day": "Day 1"})
        other = self.folder / "reels/02/unselected.json"
        other.rename(other.with_name("edit.json"))
        with self.assertRaisesRegex(Hold, "invalid_reel_scope"):
            review(self.folder, "reels")

    def test_documentary(self):
        chapters = [
            {"title": "Day", "purpose": "Arrival", "beats": [[f"{d}-000", "Arrival"]]}
            for d in range(4)
        ]
        story = {
            "title": "Film",
            "chapters": chapters,
            "why": "test",
            "hook": "open",
            "ending": "close",
        }
        write(
            self.folder / "documentaries.json",
            {"selected": "Film", "stories": [story], "shots": {}},
        )
        direct(self.folder, "documentary")
        checks = review(self.folder, "documentary")
        self.assertEqual(checks["durations"], [2880.0])

    def test_speech_extension_and_rejection(self):
        m = {"start": 1, "end": 9}
        self.assertEqual(
            window(m, {"segments": [[7, 11, "voice"]], "duration": 12}), (1, 11.45)
        )
        self.assertIsNone(window(m, {"segments": [[7, 16, "voice"]], "duration": 19}))

    def test_music_scope(self):
        directory = self.folder / "soundtracks"
        directory.mkdir(mode=0o700)
        write(
            directory / "library.json",
            {"schema": 1, "tracks": [{"file": "../song.wav", "sha256": "a" * 64}]},
        )
        with self.assertRaises(Hold):
            library(self.folder)

    def test_reject_short_dialogue(self):
        with patch.object(pilot, "ff", return_value=bytes(1200)):
            with self.assertRaises(ValueError):
                pilot.pcm("voice", 0, 2, -22, 120)
            audio = pilot.pcm("clip", 0, 2, -22, 120, optional_ambience=True)
            self.assertFalse(audio.any())

    def test_stale_direction(self):
        direct(self.folder, "timeline")
        self.data["sources"]["0-000"]["duration"] = 30
        write(self.folder / "knowledge.json", self.data)
        with self.assertRaisesRegex(Hold, "stale_direction"):
            review(self.folder, "timeline")

    def test_repeated_revision_opens_circuit(self):
        with (
            patch(
                "memory_curator_engine.studio.critics.review",
                side_effect=Hold("repeated_scene"),
            ) as critic,
            self.assertRaisesRegex(Hold, "unchanged_revision"),
        ):
            ExecutiveProducer().direct(self.folder, "timeline", self.data)
        self.assertEqual(critic.call_count, 1)
        self.assertEqual(len(load(self.folder / "editorial-checks.json")["history"]), 1)

    def test_fatal_hold_never_retried(self):
        with (
            patch(
                "memory_curator_engine.studio.critics.review",
                side_effect=Hold("music_changed"),
            ) as critic,
            self.assertRaisesRegex(Hold, "music_changed"),
        ):
            ExecutiveProducer().direct(self.folder, "timeline", self.data)
        self.assertEqual(critic.call_count, 1)

    def test_cross_day_reentry(self):
        from memory_curator_engine.studio.assess import narrative

        def check(days):
            write(
                self.folder / "render-plan.json",
                {"shots": [{"id": str(i), "day": d} for i, d in enumerate(days)]},
            )
            write(
                self.folder / "story-proposal.json",
                {"observations": {str(i): "evidence" for i in range(len(days))}},
            )
            return narrative(
                self.folder, {"first_cut": False, "product": "timeline"}, {}
            )

        self.assertEqual(check(["Day 9", "Day 10"])["days"], 2)
        for labels in [["Day 2", "Day 1"], ["Day 1", "Day 2", "Day 1"]]:
            with self.assertRaisesRegex(Hold, "timeline_order"):
                check(labels)

    def test_real_sample_change(self):
        from PIL import Image

        from memory_curator_engine.studio.direction import scenes

        cache = self.folder / "cache/vision-v1"
        cache.mkdir(parents=True)
        data = {"sources": {"a": {"day": "Day 1"}}, "moments": {}}
        for i, color in enumerate(["navy", "navy", "white"]):
            name = f"{i}.png"
            Image.new("RGB", (24, 14), color).save(cache / name)
            data["moments"][i] = {
                "file": "a",
                "key": "a",
                "start": i * 5,
                "end": i * 5 + 5,
                "frame": {"image": name},
            }
        results = scenes(self.folder, data, set())
        self.assertEqual(results[0]["scene"], results[1]["scene"])
        self.assertNotEqual(results[1]["scene"], results[2]["scene"])

    def test_chapter_transition_cache_invalidation(self):
        from memory_curator_engine.documentary.film import token

        self.assertNotEqual(
            token({"frames": 100}), token({"frames": 100, "chapter_in": True})
        )
        self.assertNotEqual(
            token({"frames": 100}), token({"frames": 100, "chapter_out": True})
        )

    def test_chapter_fades_preserve_middle(self):
        import numpy as np

        samples = np.full((pilot.RATE * 8, 2), 0.5, np.float32)
        pilot.chapter_envelope(samples, {"chapter_in": True, "chapter_out": True})
        self.assertEqual(samples[0, 0], 0)
        self.assertEqual(samples[-1, 1], 0)
        self.assertEqual(samples[pilot.RATE * 4, 0], 0.5)

    def test_alternatives_retain_day_order_and_cover_all_days(self):
        from memory_curator_engine.studio.contracts import order
        from memory_curator_engine.studio.direction import alternatives

        direct(self.folder, "timeline")
        beats = order(self.folder, "timeline")
        proposals = alternatives(self.folder, "timeline", beats)
        self.assertGreaterEqual(len(proposals), 2)
        self.assertEqual(proposals[0]["beats"], beats)
        for proposal in proposals:
            seq = proposal["beats"]
            self.assertEqual([k for k in beats if k in seq], seq)
            self.assertEqual(4, len({self.data["moments"][k]["day"] for k in seq}))

    def test_edge_repair_preserves_exact_frames(self):
        import av

        # Input ends exactly on a frame boundary. Removing the front must
        # not shorten the end or shift the start of the next clip.
        pilot.ff(
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=30",
            "-frames:v",
            45,
            "-an",
            "-c:v",
            "libx264",
            self.folder / "in.mp4",
        )
        shot = {
            "id": "test",
            "clean": True,
            "frames": 45,
            "layers": [["in.mp4", 0, 0.5]],
            "edge_hold": [8, 0],
        }
        movie = self.folder / "out.mp4"
        pilot.video(self.folder, self.folder, shot, {"landscape": True}, movie)
        with av.open(str(movie)) as c:
            self.assertEqual(45, len(list(c.decode(video=0))))
            self.assertEqual(30, c.streams.video[0].average_rate)

    def test_fallback_encoder(self):
        from subprocess import CalledProcessError

        with patch.object(pilot, "ff", side_effect=CalledProcessError(1, "ffmpeg")):
            self.assertEqual("x264", pilot.encoder(self.folder, True))
            self.assertEqual("x264", pilot.encoder(self.folder, False))

    def test_mix_rejects_escaped_file(self):
        with self.assertRaises(ValueError):
            pilot.score_track(
                self.folder, [{"file": "../outside.wav", "at": 0, "seconds": 1}], 48000
            )


class ShotOverview(unittest.TestCase):
    def test_repair_reuses_other_pictures_and_audio(self):
        from memory_curator_engine.documentary import film, hike

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            out = folder / "documentaries"
            out.mkdir()
            write(folder / "settings.json", {"input": str(folder)})
            shots = []
            for i in range(2):
                name = f"{i}.mp4"
                (folder / name).write_bytes(bytes([i]))
                shots.append(
                    {
                        "id": name,
                        "frames": 60,
                        "layers": [[name, 0, 0.5]],
                        "key": str(i),
                    }
                )
            plan = {"shots": shots, "edit": {"shots": {}}, "chapters": [], "stills": []}
            retained = set()
            with (
                patch.object(hike, "fingerprint", side_effect=lambda path: path.stem),
                patch.object(
                    film, "picture", side_effect=lambda *args: args[-1].touch()
                ) as picture,
                patch.object(
                    film,
                    "soundtrack",
                    side_effect=lambda *args: (args[2] / "audio.raw").touch(),
                ) as mix,
                patch.object(
                    hike,
                    "finish",
                    side_effect=lambda work, plan: (work / "final.mp4").touch(),
                ),
                patch.object(film, "audit", return_value={}),
                patch.object(
                    hike.sanitation,
                    "check",
                    return_value={"findings": [], "priority": 0},
                ),
                patch.object(hike.sanitation, "review_page"),
            ):
                hike.render(folder, out, plan, retained=retained)
                shots[0]["edge_hold"] = [8, 0]
                plan["edit"]["shots"]["0.mp4"] = {"edge_hold": [8, 0]}
                hike.render(folder, out, plan, retained=retained)
                self.assertEqual(picture.call_count, 3)
                self.assertEqual(mix.call_count, 1)
                shots[0]["camera_end"] = 1.5
                hike.render(folder, out, plan, retained=retained)
                self.assertEqual(mix.call_count, 2)
                self.assertEqual(picture.call_count, 3)
                self.assertEqual(len(retained), 5)

    def test_overview_includes_unflagged_short_shots_and_layers(self):
        import numpy as np

        from memory_curator_engine.documentary import sanitation

        scene = np.random.default_rng(2).integers(40, 150, (90, 160, 3), dtype=np.uint8)
        layers = [["first.mp4", 2, 0.5], ["second.mp4", 7, 0.5]]
        shots = [{"id": str(i), "layers": layers, "frames": 2} for i in range(11)]
        with tempfile.TemporaryDirectory() as work:
            out = Path(work)
            result = sanitation.scan([scene] * 22, {"shots": shots}, out)
            self.assertEqual(result["findings"], [])
            self.assertEqual(len(result["overview"]), 11)
            last = result["overview"][-1]
            self.assertEqual(last["row"], 1)
            self.assertEqual(last["layers"], layers)
            self.assertEqual(last["output_frames"][::4], [20, 21])
            self.assertTrue((out / "shots-002.jpg").is_file())
            sanitation.review_page(result, out, out / "Test.mp4")
            self.assertIn("shots-002.jpg", (out / "review.html").read_text())
