import unittest
from unittest.mock import patch

from memory_curator_engine.discovery.pilot import direct, plan, sequence


class TestPilot(unittest.TestCase):
    def setUp(self):
        self.data = {
            "sources": {
                "a": {"key": "one", "duration": 15},
                "b": {"key": "two", "duration": 8},
            },
            "moments": {
                "first": {"file": "a", "start": 2, "end": 5.5},
                "second": {"file": "b", "start": 0, "end": 4},
            },
        }
        self.story = {"beats": [["first", "Start"], ["second", "Finish"]]}

    def test_frame_clock(self):
        shots = plan(self.data, self.story, {"shots": {}})
        self.assertEqual(shots[0]["frames"], 105)
        self.assertEqual(shots[1]["at"], 3.5)

    def test_bad_panels_and_captions(self):
        for bad in [
            {"panels": [["b", 1, 0.5]]},
            {"panels": [["b", 7, 0.5]]},
            {"center": 1.1},
            {"subs": [[0, 4, "long"]]},
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                plan(self.data, self.story, {"shots": {"first": bad}})

    def test_director_revises_invalid_evidence(self):
        context = {"story": self.story, "moments": self.data["moments"]}
        with patch(
            "memory_curator_engine.discovery.pilot.consult",
            side_effect=[{"invented": {}}, {"first": {"center": 0.32}}],
        ) as agent:
            result = direct(None, context, self.data, {"shots": {}})
            self.assertEqual(result["shots"]["first"]["center"], 0.32)
            self.assertIn("correction", agent.call_args.args[1])

    def test_extended_cut_uses_checked_intervals_without_changing_pitch(self):
        view = {
            "id": "ridge",
            "file": "a",
            "key": "one",
            "start": 6,
            "end": 11,
            "direction": "Pan",
        }
        edit = {
            "timeline": [{"id": "first", "direction": "Start"}, view],
            "shots": {"ridge": {"end_center": 0.65, "clean": True}},
        }
        data, story = sequence(self.data, self.story, edit)
        shots = plan(data, story, edit)
        self.assertEqual(shots[-1]["frames"], 150)
        self.assertNotIn("ridge", self.data["moments"])
        self.assertEqual(self.story["beats"][-1][0], "second")
        with self.assertRaises(ValueError):
            sequence(self.data, self.story, {"timeline": [dict(view, key="stale")]})

    def test_landscape_and_detail_layouts(self):
        story = {"beats": [["first", "Open"]]}
        edit = {"shots": {"first": {"detail": True, "panels": [["b", 0, 0.5]]}}}
        self.assertEqual(len(plan(self.data, story, edit)[0]["layers"]), 2)
        with self.assertRaises(ValueError):
            plan(self.data, story, dict(edit, landscape=True))
        for bad in [
            {"end_center": -1},
            {"detail": True},
            {"vista": True, "panels": [["b", 0, 0.5]]},
        ]:
            with self.assertRaises(ValueError):
                plan(self.data, story, {"shots": {"first": bad}})

    def test_cinema_keeps_full_width_source_and_adds_second_angle(self):
        from memory_curator_engine.discovery.cinema import prepare

        edit = {
            "shots": {
                "first": {
                    "place": "Lake",
                    "note": "At the shore.",
                    "panels": [["b", 4, 0.45]],
                },
                "second": {
                    "place": "Forest",
                    "note": "Through the trees.",
                    "magnify": True,
                    "zoom": 1.5,
                },
            }
        }
        shots = prepare(self.data, self.story, edit)
        self.assertEqual(shots[0]["layers"], [["a", 2, 0.5], ["b", 4, 0.45]])
        self.assertEqual(shots[1]["layers"][0], shots[1]["layers"][1])
        self.assertAlmostEqual(shots[0]["progress"], 3.5 / 7.5)
        self.assertEqual(shots[1]["progress"], 1)

    def test_cinema_validates_framing_and_copy(self):
        from memory_curator_engine.discovery.cinema import prepare

        story = {"beats": [["first", "Start"]]}
        first = {"place": "Lake", "note": "At the shore.", "panels": [["b", 0, 0.5]]}
        for overrides in [
            {"zoom": 2.1},
            {"vertical": -1},
            {"place": ""},
            {"panels": []},
            {"note": ""},
        ]:
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                prepare(self.data, story, {"shots": {"first": {**first, **overrides}}})
