from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from memory_curator_engine import automatic, editorial, selection
from memory_curator_engine.discovery.index import fingerprint, knowledge, read, save


class Safeguards(TestCase):
    def test_widescreen_planning_keeps_originals_in_archive(self):
        from memory_curator_engine.discovery import pilot

        dims = {"wide": (1920, 1080), "phone": (1080, 1920), "square": (1080, 1080)}
        sources = {k: {"width": w, "height": h} for k, (w, h) in dims.items()}
        data = {
            "sources": {k: {"duration": 5, "key": k} for k in dims},
            "moments": {k: {"file": k, "start": 0, "end": 3} for k in dims},
        }
        wide = selection.widescreen_data(data, sources)
        self.assertEqual(list(wide["moments"]), ["wide"])
        self.assertEqual(set(wide["sources"]), set(dims))
        self.assertEqual(set(data["moments"]), set(dims))
        edit = {
            "landscape": True,
            "shots": {},
            "timeline": [
                dict(
                    data["moments"]["phone"], id="custom", key="phone", direction="Ice"
                )
            ],
        }
        subset, story = pilot.sequence(wide, {}, edit)
        with self.assertRaisesRegex(ValueError, "16:9"):
            pilot.plan(subset, story, edit)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.root = self.folder / "trip"
        self.root.mkdir()

    def test_photo_plan_accounts_for_every_original(self):
        path = self.root / "view.jpg"
        exif = Image.Exif()
        exif[274] = 6
        Image.linear_gradient("L").resize((400, 200)).save(path, exif=exif)
        (self.root / "copy.jpg").write_bytes(path.read_bytes())
        (self.root / "bad.jpg").write_bytes(b"broken")
        originals = {p: fingerprint(p) for p in self.root.iterdir()}
        automatic.create(self.root, self.folder, stage="plan")
        folder = next((self.folder / ".hikes").glob("auto-*"))
        rows = read(folder / "selection.json")["sources"]
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows["bad.jpg"]["status"], "unreadable")
        self.assertEqual(read(folder / "brief.json")["exact_copies"], 1)
        (candidate,) = [r for r in rows.values() if r["status"] == "candidate"]
        self.assertEqual((candidate["width"], candidate["height"]), (200, 400))
        self.assertIn("album_purpose", candidate["scores"])
        self.assertEqual(originals, {p: fingerprint(p) for p in self.root.iterdir()})
        selection.check_sources(self.root, folder)
        path.write_bytes(b"x" * path.stat().st_size)
        with self.assertRaisesRegex(ValueError, "Source changed"):
            selection.check_sources(self.root, folder)

    def test_video_similarity_needs_three_matching_frames_and_duration(self):
        row = {"kind": "video", "duration_seconds": 10, "sample_hashes": [0, 0, 0]}
        self.assertTrue(selection.similar(row, dict(row, sample_hashes=[1, 2, 4])))
        self.assertFalse(selection.similar(row, dict(row, duration_seconds=11)))
        for hashes in ([1, 2, None], [0, 0, 255], [0, 0]):
            self.assertFalse(selection.similar(row, dict(row, sample_hashes=hashes)))

    def test_prefer_audio_but_preserve_other_days_and_distinct_recordings(self):
        sources = {}
        moments = {}
        for name, day, silent in [
            ("original", 1, False),
            ("copy", 1, True),
            ("voice", 1, False),
            ("other", 2, True),
        ]:
            sources[name] = {
                "silent": silent,
                "similar_to": "original",
                "scores": {"reel_purpose": 80, "documentary_purpose": 70},
            }
            moments[name] = {
                "file": name,
                "day": day,
                "start": 0,
                "end": 4,
                "frame": {"quality": 0.9},
            }
        rows = selection.selected_timeline({"sources": sources, "moments": moments})
        self.assertEqual([r["file"] for r in rows if r["alternate_for"]], ["copy"])
        self.assertEqual(moments["copy"]["alternate_for"], "original")

    def test_clip_transcripts_before_day_detection(self):
        save(self.folder / "cache/vision-v1/k.json", {"duration": 4, "frames": []})
        save(
            self.folder / "cache/speech-tiny/k.json",
            {"segments": [[-1, 6, "day one"], [5, 7, "day two"]]},
        )
        data = knowledge(self.folder, {"a": {"key": "k"}}, {}, {})
        self.assertEqual(data["sources"]["a"]["segments"], [[0, 4, "day one"]])
        self.assertEqual(len(data["possible_announcements"]), 1)

    def test_coverage_and_cross_reel_reuse(self):
        save(self.folder / "settings.json", {"input": str(self.root)})
        source = {"key": "k", "day": "Day 1", "duration": 10}
        moment = {"key": "k", "file": "x", "day": "Day 1", "start": 0, "end": 4}
        data = {"sources": {"x": source}, "moments": {"a": moment}}
        save(self.folder / "knowledge.json", data)
        stories = [
            {"title": t, "day": "Day 1", "beats": [["a", "view"]]}
            for t in ("one", "two")
        ]
        save(self.folder / "stories.json", {"ranked": stories})
        report = {
            "sources": {"x": {"status": "candidate", "kind": "video", "sha256": "k"}}
        }

        def validate():
            selection.validate_plans(self.folder, self.root, report, False, True, False)

        with self.assertRaisesRegex(ValueError, "Missing reel coverage"):
            validate()
        save(self.folder / "reels/1/edit.json", {"title": "one", "shots": {}})
        validate()
        save(self.folder / "reels/2/edit.json", {"title": "two", "shots": {}})
        with self.assertRaisesRegex(ValueError, "Repeated footage"):
            validate()
        moment["end"] = 12
        save(self.folder / "knowledge.json", data)
        with self.assertRaisesRegex(ValueError, "time range"):
            validate()

    def test_priority_requires_render_specific_review(self):
        path = self.folder / "reels/01/reel.mp4"
        scan = path.parent / "sanitation/scan.json"
        save(scan, {"priority": 1, "findings": [{}]})
        path.write_bytes(b"clip")
        files = {"A.mp4": path}
        editorial.record_review(self.folder, files)
        with self.assertRaisesRegex(ValueError, "high-priority"):
            editorial.reviewed_files(self.folder)
        save(
            self.folder / "review-decisions.json",
            {fingerprint(path): "Trail sign verified in context"},
        )
        self.assertEqual(editorial.reviewed_files(self.folder), files)
        save(scan, {"priority": 0, "findings": []})
        with self.assertRaisesRegex(ValueError, "changed draft"):
            editorial.reviewed_files(self.folder)

    def test_failed_copy_never_publishes_an_edition(self):
        path = self.folder / "book.pdf"
        path.write_bytes(b"book")
        files = {"A.pdf": path}
        editorial.record_review(self.folder, files)
        with (
            patch.object(
                automatic.shutil,
                "copyfile",
                side_effect=lambda src, dst: dst.write_bytes(b"partial"),
            ),
            self.assertRaisesRegex(ValueError, "Delivery copy differs"),
        ):
            automatic.deliver(self.root, self.folder, files, reviewed=True)
        self.assertEqual(list((self.root / "MemoryCurator Output").iterdir()), [])

    def test_unusable_video_does_not_block_photo_books(self):
        Image.linear_gradient("L").save(self.root / "view.jpg")
        (self.root / "video.mp4").touch()
        clock = {
            "view.jpg": {"time": "2026-01-01T00:00:00", "kind": "photo"},
            "video.mp4": {"time": "2026-01-01T00:01:00", "kind": "video"},
        }
        candidate = {"status": "candidate", "scores": {"album_purpose": 70}}
        report = {
            "sources": dict.fromkeys(clock, candidate),
            "similar_pairs": [],
            "warnings": [],
        }
        with (
            patch.object(automatic, "timeline", return_value=(clock, [])),
            patch.object(selection, "audit", return_value=report),
            patch.object(
                automatic, "analyze", return_value={"moments": {}, "sources": {}}
            ),
        ):
            automatic.create(self.root, self.folder, stage="plan")
        folder = next((self.folder / ".hikes").glob("auto-*"))
        self.assertTrue((folder / "albums/book.json").is_file())
        self.assertIn("No usable video", read(folder / "brief.json")["warnings"][0])

    def test_audio_change_invalidates_review(self):
        recipe = self.folder / "reels/01/edit.json"
        save(recipe, {"music": "cue.wav"})
        track = recipe.parent / "cue.wav"
        track.write_bytes(b"first")
        path = recipe.parent / "reel.mp4"
        path.write_bytes(b"render")
        save(recipe.parent / "sanitation/scan.json", {"priority": 0, "findings": []})
        editorial.record_review(self.folder, {"A.mp4": path})
        track.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "changed draft"):
            editorial.reviewed_files(self.folder)
