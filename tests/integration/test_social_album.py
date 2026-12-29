import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from memory_curator_engine.albums import social
from memory_curator_engine.studio.assess import narrative, visual
from memory_curator_engine.studio.quality import Hold, technical


class SocialAlbum(unittest.TestCase):
    def test_sampling_and_scope(self):
        photos = [str(i) for i in range(29)]
        days = [{"photos": photos}]
        book = {"title": "Birthday", "short": days, "complete": days}
        self.assertEqual(social.outputs(book), [])
        book["social"] = True
        items = social.chapters(book)
        self.assertEqual(len(items), 5)
        self.assertEqual(items[-1]["photos"][-1], "28")
        self.assertEqual(len(social.outputs(book)), 11)
        for group in ([], ["private"], ["0", "0"], photos[:5]):
            book["social"] = [{"title": "Party", "photos": group}]
            with self.assertRaises(ValueError):
                social.chapters(book)
        book["social"] = [{"title": "Party", "photos": ["1"]}] * 2
        with self.assertRaises(ValueError):
            social.chapters(book)

    def test_real_export_and_delivery_constraints(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            album = folder / "albums"
            album.mkdir()
            source = folder / "test.jpg"
            img = Image.new("RGB", (500, 730), "teal")
            meta = Image.Exif()
            meta[270] = "private"
            img.save(source, exif=meta)
            days = [{"photos": [source.name]}]
            book = {
                "root": tmp,
                "title": "Party",
                "short": days,
                "complete": days,
                "cover": [source.name],
                "social": True,
            }
            (album / "book.json").write_text(json.dumps(book))
            outputs = social.render(folder, book)
            self.assertEqual(list(outputs), social.outputs(book))
            for name, path in outputs.items():
                technical(path, slideshow=name == social.MOVIE)
            with self.assertRaises(Hold):
                technical(outputs[social.MOVIE])
            with self.assertRaises(Hold):
                technical(source)
            self.assertGreater(visual(folder, outputs)["sampled_frames"], 0)
            outputs.update(
                {
                    "Highlights.pdf": album / "short.pdf",
                    "Complete.pdf": album / "complete.pdf",
                }
            )
            payload = {"first_cut": False, "product": "albums"}
            self.assertEqual(narrative(folder, payload, outputs)["slideshow_photos"], 1)
            del outputs["Carousel 02.jpg"]
            with self.assertRaises(Hold):
                narrative(folder, payload, outputs)


class ScoredAlbum(unittest.TestCase):
    def test_daily_sampling(self):
        from memory_curator_engine.albums.motion import direct

        day = {"title": "Friends", "photos": [str(i) for i in range(41)]}
        book = {"complete": [day]}
        with self.assertRaises(ValueError):
            direct(book, [{}])
        plan = direct(book, [{}, {}])
        photos = [name for act in plan["days"][0]["acts"] for name in act["photos"]]
        self.assertEqual(len(set(photos)), 24)
        self.assertEqual(photos[0], "0")
        self.assertEqual(photos[-1], "40")

    def test_direct_critique_render_and_listen(self):
        import math
        import wave

        import numpy as np

        from memory_curator_engine.albums import motion
        from memory_curator_engine.studio.audio import direct, inspect_mix

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / "albums"
            folder.mkdir()
            Image.new("RGB", (300, 500), "orange").save(root / "a.jpg")
            day = {"title": "Ceremony", "photos": ["a.jpg"]}
            book = {
                "root": str(root),
                "title": "Ceremony",
                "cover": ["a.jpg"],
                "complete": [day],
                "short": [day],
                "social": True,
            }
            tracks = []
            for freq in [400, 900]:
                source = root / "probe.wav"
                with wave.open(str(source), "wb") as wav:
                    wav.setparams((2, 2, 48000, 0, "NONE", "NONE"))
                    tone = np.sin(np.arange(4 * 48000) * 2 * np.pi * freq / 48000)
                    wav.writeframes((tone * 6000).astype("<i2").repeat(2).tobytes())
                sha = motion.fingerprint(source)
                source.rename(root / f"score-{sha}.wav")
                tracks.append({"sha256": sha, "frames": 105})
            book["motion"] = motion.direct(book, [tracks[0]] * 2)
            with self.assertRaisesRegex(ValueError, "Repeated soundtrack"):
                motion.critique(root, book)
            book["motion"] = motion.direct(book, tracks)
            act = book["motion"]["days"][0]["acts"][0]
            for bad in [["missing.jpg"], ["a.jpg", "a.jpg"]]:
                act["photos"] = bad
                with self.assertRaises(ValueError):
                    motion.critique(root, book)
            act["photos"] = ["a.jpg"]
            book["motion"]["rejections"] = {"a.jpg": "obstruction"}
            with self.assertRaisesRegex(ValueError, "Rejected photo"):
                motion.critique(root, book)
            del book["motion"]["rejections"]
            previews = root / "previews"
            proposal = motion.prepare(
                root, book, [motion.score_path(root, t) for t in tracks], previews
            )
            self.assertEqual(proposal, book)
            self.assertTrue((previews / "listening.json").is_file())
            self.assertFalse((root / "audio-review.json").exists())
            checks = motion.critique(root, book)
            self.assertEqual(len(checks), 2)
            (root / "compiled-critique.json").write_text(json.dumps(checks))
            (folder / "book.json").write_text(json.dumps(book))
            outputs = social.render(root, book)
            for name, (_, score) in motion.movies(book).items():
                path = outputs[name]
                technical(path, slideshow=True, scored=True)
                with self.assertRaises(Hold):
                    technical(path, slideshow=True)
                preview = root / "sample.m4a"
                motion.mix(root, score, preview)
                mix, t, audible = inspect_mix(preview)
                self.assertTrue(audible)
                self.assertEqual(inspect_mix(path), inspect_mix(preview))
                review = {
                    "schema": 1,
                    "method": "full-listen",
                    "mix": mix,
                    "spans": [
                        {
                            "end_ms": math.ceil(1000 * t),
                            "kind": "ambience",
                            "language": "zxx",
                        }
                    ],
                }
                self.assertEqual(
                    direct(path, root, None, review=review)["treatment"], "retain"
                )
                review["mix"] = "a" * 64
                with self.assertRaises(Hold):
                    direct(path, root, None, review=review)
            outputs.update(
                {
                    "Highlights.pdf": folder / "short.pdf",
                    "Complete.pdf": folder / "complete.pdf",
                }
            )
            payload = {"first_cut": False, "product": "albums"}
            self.assertEqual(narrative(root, payload, outputs)["scored_shows"], checks)
            motion.score_path(root, tracks[1]).write_bytes(b"corrupt")
            with self.assertRaises(ValueError):
                motion.critique(root, book)


class DefaultSlideshows(unittest.TestCase):
    def test_applicable(self):
        from memory_curator_engine.studio.private import applicable
        from memory_curator_engine.studio.production import PRODUCTS

        self.assertEqual(set(applicable({".jpg", ".mp4"})), set(PRODUCTS))
        self.assertEqual(len(PRODUCTS), 6)
        self.assertEqual(set(applicable({".jpg"})), {"albums", "capsule", "slideshows"})
        self.assertNotIn("slideshows", applicable({".mp4"}))

    def test_plan_with_and_without_music(self):
        from memory_curator_engine.albums.motion import movies
        from memory_curator_engine.studio.contracts import load, write
        from memory_curator_engine.studio.slideshows import plan

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / "job"
            path = folder / "albums/book.json"
            path.parent.mkdir(parents=True)
            days = [
                {"title": "First", "photos": ["a.jpg"]},
                {"title": "Second", "photos": ["b.jpg"]},
            ]
            book = {"title": "Trip", "root": tmp, "short": days, "complete": days}
            write(path, book)
            plan(folder, root)
            self.assertEqual(
                load(folder / "slideshow-request.json")["status"],
                "slideshow_music_required",
            )
            self.assertNotIn("motion", load(path))
            synthetic_library(root)
            plan(folder, root)
            report = load(folder / "slideshow-request.json")
            self.assertEqual(report["status"], "listening_required")
            self.assertEqual(report["photo_counts"], [2, 1, 1])
            self.assertEqual(len(load(folder / report["previews"])), 3)
            proposed = load(path)
            self.assertEqual(
                len({s["sha256"] for _, s in movies(proposed).values()}), 3
            )
            self.assertFalse((folder / "audio-review.json").exists())
            plan(folder, root)
            self.assertEqual(load(path), proposed)


def synthetic_library(root):
    import wave

    import numpy as np

    from memory_curator_engine.discovery.index import fingerprint
    from memory_curator_engine.studio.contracts import write

    directory = root / "soundtracks"
    directory.mkdir(mode=0o700)
    entries = []
    for index, hz in enumerate([230, 430, 650]):
        path = directory / f"fixture-{index}.wav"
        with wave.open(str(path), "wb") as stream:
            stream.setparams((2, 2, 48000, 0, "NONE", "NONE"))
            tone = np.sin(np.arange(8 * 48000) * 2 * np.pi * hz / 48000)
            stream.writeframes((tone * 6000).astype("<i2").repeat(2).tobytes())
        entries.append({"file": path.name, "sha256": fingerprint(path)})
    write(directory / "library.json", {"schema": 1, "tracks": entries})
