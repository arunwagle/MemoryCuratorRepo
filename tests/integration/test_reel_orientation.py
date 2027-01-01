"""Check the actual decoded dimensions against the selected reel format."""

import tempfile
import unittest
from pathlib import Path

from memory_curator_engine.discovery.pilot import ff, video
from memory_curator_engine.studio.framing import crop_score, has_black_border
from memory_curator_engine.studio.quality import Hold, technical


class ReelOrientation(unittest.TestCase):
    def test_landscape_source_pans_across_portrait_without_mattes(self):
        import av
        import numpy as np

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = folder / "pan.mp4"
            ff(
                "-f",
                "lavfi",
                "-i",
                "color=white:s=320x180:r=30:d=0.6,drawbox=x=0:y=0:w=160:h=180:color=gray:t=fill",
                source,
            )
            output = folder / "portrait.mp4"
            video(
                folder,
                folder,
                {
                    "layers": [[source.name, 0, 0.2]],
                    "end_center": 0.8,
                    "frames": 12,
                    "full_frame": True,
                    "clean": True,
                },
                {"landscape": False},
                output,
            )
            with av.open(str(output)) as movie:
                frames = [f.to_ndarray(format="gray") for f in movie.decode(video=0)]
            self.assertEqual(len(frames), 12)
            self.assertEqual(frames[0].shape, (1920, 1080))
            self.assertGreater(frames[-1].mean() - frames[0].mean(), 80)
            for frame in frames:
                self.assertFalse(has_black_border(frame))
                self.assertTrue(
                    np.allclose(frame[:30].mean(), frame[950:980].mean(), atol=3)
                )

    def test_each_border_and_clean_fades(self):
        import numpy as np

        picture = np.full((480, 270), 120, dtype=np.uint8)
        self.assertFalse(has_black_border(picture))
        self.assertFalse(has_black_border(picture * 0))
        for rotation in range(4):
            sample = np.rot90(picture, rotation).copy()
            sample[:18, :] = 3
            self.assertTrue(has_black_border(sample))
            sample[:18, ::2] = 120
            self.assertFalse(has_black_border(sample))

    def test_motion_guides_crop_on_either_axis(self):
        import numpy as np

        still = np.full((160, 160), 90, dtype=float)
        moved = still.copy()
        moved[25:60, 110:140] = 220
        score, x = crop_score([still, moved], 0.32, False)
        _, y = crop_score([still, moved], 0.32, True)
        self.assertGreater(x, 0.65)
        self.assertLess(y, 0.4)
        self.assertGreater(score, crop_score([still, moved], 0.32, False, 0.2)[0])

    def test_portrait_source_in_landscape_edit(self):
        import av

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = folder / "portrait.mp4"
            ff("-f", "lavfi", "-i", "color=teal:s=180x320:r=30:d=0.4", source)
            output = folder / "wide.mp4"
            video(
                folder,
                folder,
                {
                    "layers": [[source.name, 0, 0.5]],
                    "frames": 6,
                    "full_frame": True,
                    "clean": True,
                },
                {"landscape": True},
                output,
            )
            with av.open(str(output)) as movie:
                frame = next(movie.decode(video=0))
                self.assertEqual((frame.width, frame.height), (1920, 1080))
                self.assertGreater(frame.to_ndarray(format="gray")[:, :20].mean(), 10)

    def test_only_the_planned_orientation_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            for size, landscape in [("1080x1920", False), ("1920x1080", True)]:
                movie = Path(tmp) / (size + ".mp4")
                ff(
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=teal:s={size}:r=30:d=0.2",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=48000:cl=stereo",
                    "-t",
                    "0.2",
                    "-c:v",
                    "libx264",
                    "-c:a",
                    "aac",
                    movie,
                )
                technical(movie, reel_landscape=landscape)
                with self.assertRaisesRegex(Hold, "frame_coverage"):
                    technical(movie, reel_landscape=not landscape)
                if not landscape:
                    with self.assertRaisesRegex(Hold, "frame_coverage"):
                        technical(movie)

    def test_daily_cuts_choose_independently_and_fill_each_screen(self):
        from memory_curator_engine import automatic, selection
        from memory_curator_engine.discovery import pilot
        from memory_curator_engine.discovery.index import read, save
        from memory_curator_engine.studio import contracts
        from memory_curator_engine.studio.assess import visual

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            data = {"sources": {}, "moments": {}}
            inventory = {}
            for i in range(4):
                mid = str(i)
                name = mid + ".mp4"
                w, h = (320, 180) if i < 2 else (180, 320)
                ff("-f", "lavfi", "-i", f"testsrc2=s={w}x{h}:r=30:d=1", folder / name)
                inventory[name] = {
                    "width": w,
                    "height": h,
                    "sha256": mid,
                    "status": "candidate",
                    "duration_seconds": 1,
                    "kind": "video",
                }
                data["sources"][name] = {
                    "day": "Day 1",
                    "key": mid,
                    "duration": 1,
                    "silent": True,
                    "widescreen": i < 2,
                }
                data["moments"][mid] = {
                    "day": "Day 1",
                    "file": name,
                    "key": mid,
                    "start": 0,
                    "end": 0.8,
                    "speech": "",
                    "text": "mountains" if i < 2 else "people",
                    "frame": {"quality": 1},
                }
            save(folder / "knowledge.json", data)
            save(folder / "selection.json", {"sources": inventory})
            save(folder / "settings.json", {"input": str(folder)})
            automatic.make_plans(folder, folder, data, {}, include_film=False)
            catalog = contracts.plan(folder, "reels", "snapshot")
            contracts.compile_plan(folder, "reels", "snapshot", catalog["revision"])
            selection.validate_plans(
                folder, folder, {"sources": inventory}, False, True, False
            )
            cuts = read(folder / "render-plan.json")["reel_framing"]
            self.assertEqual(
                [c["orientation"] for c in cuts.values()], ["landscape", "portrait"]
            )
            outputs = {}
            for recipe, name in zip(
                sorted(folder.glob("reels/*/edit.json")), cuts, strict=True
            ):
                edit = read(recipe)
                self.assertTrue(all(o["full_frame"] for o in edit["shots"].values()))
                pilot.run(folder, recipe)
                outputs[name] = recipe.parent / "reel.mp4"
                technical(outputs[name], reel_landscape=edit["landscape"])
            self.assertEqual(visual(folder, outputs, reels=True)["sampled_frames"], 96)

    def test_one_frame_bar_blocks_daily_reel(self):
        from memory_curator_engine.studio.assess import visual
        from memory_curator_engine.studio.framing import check_movie

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            movie = folder / "daily.mp4"
            ff(
                "-f",
                "lavfi",
                "-i",
                "color=white:s=480x270:r=30:d=9,drawbox=x=0:y=0:w=iw:h=30:color=black:t=fill:enable='eq(n,137)'",
                movie,
            )
            with self.assertRaisesRegex(Hold, "black_border_detected"):
                visual(folder, {movie.name: movie}, reels=True)
            with self.assertRaisesRegex(Hold, "black_border_detected"):
                check_movie(movie)

    def test_legacy_builder_frames_before_naming_and_rendering(self):
        from types import SimpleNamespace

        import av

        from memory_curator_engine.reels import report

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = folder / "wide.mp4"
            ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=1", source)
            config = report.load_reel_config(
                {
                    "reel_builder": {
                        "dry_run": False,
                        "render": {
                            "enabled": True,
                            "width": 180,
                            "height": 320,
                            "audio_mode": "mute",
                        },
                    }
                },
                folder,
            )
            candidate = SimpleNamespace(
                source_media_path=source.name,
                segment_start_seconds=0,
                segment_end_seconds=0.8,
                segment_duration_seconds=0.8,
                speed_factor=1,
                media_set="day",
            )
            cut = report.ReelSelection(candidate, 1, 0, 0.8, "vista")
            config, cuts = report.frame_selections(config, folder, [cut])
            path = folder / report.output_file_for(config).name
            self.assertIn("landscape", path.name)
            self.assertEqual(
                report.render_reel(config, folder, cuts, path)[0], "rendered"
            )
            with av.open(str(path)) as movie:
                frame = next(movie.decode(video=0))
                self.assertEqual((frame.width, frame.height), (320, 180))

    def test_sideways_detections_map_back_to_source(self):
        from unittest.mock import Mock

        import numpy as np

        from memory_curator_engine.studio.framing import face_boxes

        model = Mock()
        model.detect.side_effect = [
            (0, None),
            (0, [[10, 60, 20, 10]]),
            (0, [[70, 130, 20, 10]]),
        ]
        boxes = face_boxes(np.zeros((100, 200, 3), dtype=np.uint8), model)
        np.testing.assert_allclose(boxes, [(0.3, 0.7, 0.35, 0.9)] * 2)

    def test_face_margin_both_axes_and_pan(self):
        from memory_curator_engine.studio.framing import score_shot

        boxes = [(0.31, 0.72, 0.35, 0.80), (0.29, 0.75, 0.33, 0.84)]
        _, pos = score_shot(
            [], 1920, 1080, {"center": 0.46, "end_center": 0.76}, boxes=boxes
        )
        for x in (pos["portrait"][1], pos["portrait", "end"]):
            self.assertLess(x - (9 / 16) ** 2 / 2, 0.26)
            self.assertGreater(x + (9 / 16) ** 2 / 2, 0.38)
        _, pos = score_shot([], 1080, 1920, {}, boxes=boxes)
        self.assertGreater(pos["landscape"][1] + (9 / 16) ** 2 / 2, 0.87)

    def test_face_conflict_lowers_score_and_preserves_visible_group(self):
        from memory_curator_engine.studio.framing import score_shot

        boxes = [(0.1, 0.4, 0.15, 0.6), (0.18, 0.4, 0.23, 0.6), (0.9, 0.4, 0.95, 0.6)]
        scores, pos = score_shot([], 1920, 1080, {}, boxes=boxes)
        self.assertAlmostEqual(scores["portrait"], (9 / 16) ** 2 * 2 / 3)
        self.assertEqual(scores["landscape"], 1)
        self.assertLess(pos["portrait"][1], 0.25)
