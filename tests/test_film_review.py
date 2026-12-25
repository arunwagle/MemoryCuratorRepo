import tempfile
import unittest
from pathlib import Path

import numpy as np

from memory_curator_engine.documentary import film, sanitation


class TestFilmReview(unittest.TestCase):
    def test_persistent_borders_block_review_but_fades_do_not(self):
        scene = np.full((90, 160, 3), 90, dtype=np.uint8)
        black = np.zeros_like(scene)
        self.assertFalse(sanitation.has_black_borders(black))
        for sidebars in (True, False):
            frame = scene.copy()
            if sidebars:
                frame[:, :10] = frame[:, -10:] = 0
            else:
                frame[:6] = frame[-6:] = 0
            plan = {"shots": [{"id": "a", "layers": [["a.mov", 0, 0.5]], "frames": 9}]}
            with tempfile.TemporaryDirectory() as work:
                result = sanitation.scan(
                    [frame, scene, black] + [frame] * 6, plan, work
                )
            self.assertEqual(result["priority"], 1)
            bars = next(f for f in result["findings"] if f["reason"] == "black borders")
            self.assertEqual((bars["first"], bars["last"]), (3, 8))

    def test_obstruction_between_keyframes(self):
        scene = np.random.default_rng(1).integers(50, 180, (90, 160, 3), dtype=np.uint8)
        hand = scene.copy()
        hand[:, :105] = (85, 117, 195)
        plan = {
            "shots": [{"id": "peak", "layers": [["ridge.mp4", 2, 0.5]], "frames": 5}]
        }
        with tempfile.TemporaryDirectory() as work:
            out = Path(work)
            result = sanitation.scan([scene, hand, hand, scene, scene], plan, out)
            self.assertEqual(result["priority"], 1)
            flag = result["findings"][0]
            self.assertEqual((flag["first"], flag["last"]), (1, 2))
            self.assertTrue((out / flag["preview"]).exists())
            sanitation.review_page(result, out, out / "Ridge.mp4")
            self.assertIn("ridge.mp4", (out / "review.html").read_text())

    def test_missing_frames_and_exposure(self):
        black = np.zeros((90, 160, 3), dtype=np.uint8)
        self.assertIn("exposure", sanitation.reasons(sanitation.features(black)))
        with (
            tempfile.TemporaryDirectory() as work,
            self.assertRaisesRegex(ValueError, "ends before"),
        ):
            sanitation.scan([], {"shots": [{"frames": 2}]}, work)

    def test_safe_ranges(self):
        shot = {"frames": 150, "keep_frames": [[0, 20], [71, 150]]}
        sanitation.validate_ranges(shot)
        self.assertNotEqual(film.token(shot), film.token({"frames": 150}))
        for ranges in [[[5, 151]], [[40, 60], [55, 150]], [[0, 34]], []]:
            with self.assertRaises(ValueError):
                sanitation.validate_ranges({**shot, "keep_frames": ranges})
        with self.assertRaisesRegex(ValueError, "speaking"):
            sanitation.validate_ranges({**shot, "subs": [[0, 1, "Hello"]]})
