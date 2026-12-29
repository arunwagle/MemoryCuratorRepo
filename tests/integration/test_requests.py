"""Metadata-only scope tests. No encoders, models, originals or providers."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from memory_curator_engine.intent import resolve
from memory_curator_engine.operations.postgres_identity import Hold
from memory_curator_engine.studio import contracts, scenario
from memory_curator_engine.studio.assess import narrative


class Requests(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(
            resolve("Create me a photo album"),
            {"product": "albums", "edition": "short"},
        )
        self.assertEqual(
            resolve("create a complete photo book"),
            {"product": "albums", "edition": "complete"},
        )
        for prompt, product in [
            ("only a timeline", "timeline"),
            ("daily floating slideshows", "slideshows"),
            ("time capsule", "capsule"),
            ("a documentary", "documentary"),
            ("make reels", "reels"),
        ]:
            self.assertEqual(resolve(prompt), {"product": product})
        self.assertEqual(
            resolve(
                "Create me a instagram video of all the pushups we did during the trip."
            ),
            {"product": "reels", "topic": "pushups"},
        )
        self.assertEqual(
            resolve("Make a reel featuring waterfalls across all days")["topic"],
            "waterfalls",
        )
        self.assertEqual(resolve("a push-up reel")["topic"], "push-up")
        self.assertEqual(resolve("one Instagram video")["reel"], 1)
        for prompt in [
            "",
            "just memories",
            "album and reels",
            "no documentary",
            "without a timeline",
        ]:
            with self.assertRaises(ValueError):
                resolve(prompt)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()

    def save(self, name, value):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        contracts.write(path, value)

    def test_candidates_are_advisory(self):
        import numpy as np

        from memory_curator_engine.studio.semantic import rank_scenario

        result = rank_scenario(
            ["first", "second", "third"],
            np.array([[1.0, 0.0], [0.0, 1.0], [0.0, 1.0]]),
            np.array([0.0, 1.0]),
            1000,
        )
        self.assertTrue(result["advisory"])
        self.assertEqual(result["sampled"], 3)
        self.assertEqual(result["eligible"], 1000)
        self.assertEqual(
            [r["id"] for r in result["candidates"]], ["second", "third", "first"]
        )
        self.assertNotIn("approved", result)

    def test_orientation_uses_selected_time_and_request(self):
        moments = {
            "wide": {"file": "a", "start": 0, "end": 8},
            "tall": {"file": "b", "start": 1, "end": 5},
            "unused": {"file": "b", "start": 0, "end": 60},
        }
        sources = {
            "a": {"width": 1920, "height": 1080},
            "b": {"width": 1080, "height": 1920},
        }
        edit = {"shots": {"wide": {}, "tall": {}}}

        def landscape(text):
            from memory_curator_engine.studio.framing import choose_landscape, compare

            data = {"moments": moments, "sources": sources}
            scores, _ = compare(self.folder, edit, data, sources)
            return choose_landscape(resolve(text), edit, scores)

        self.assertTrue(landscape("a pushup reel"))
        self.assertFalse(landscape("a vertical pushup reel"))
        moments["wide"]["end"] = 4
        self.assertFalse(landscape("a pushup reel"))
        moments["wide"]["end"] = 2
        self.assertFalse(landscape("a pushup reel"))
        self.assertTrue(landscape("a reel of pushups in landscape mode"))
        edit["landscape"] = True
        self.assertTrue(landscape("a pushup reel"))
        self.assertFalse(landscape("a portrait reel about pushups"))
        self.assertEqual(resolve("a reel of landscapes")["topic"], "landscapes")
        with self.assertRaises(ValueError):
            resolve("a vertical reel of pushups in landscape mode")

    def test_album_renderer(self):
        from types import SimpleNamespace

        from memory_curator_engine.albums import books

        pages = [{"photos": ["sample.jpg"]}]
        self.save(
            "albums/book.json",
            {
                "root": str(self.folder),
                "cover": ["sample.jpg"],
                "short": pages,
                "complete": pages,
            },
        )
        with (
            patch.object(Path, "is_file", return_value=True),
            patch.object(books, "render") as render,
        ):
            books.run(
                self.folder,
                SimpleNamespace(photos=None, execute=True, editions=("short",)),
            )
            render.assert_called_once()
            self.assertEqual(render.call_args.args[1], "short")

    def test_cli(self):
        import sys

        from memory_curator_engine import cli

        with (
            patch.object(
                sys,
                "argv",
                [
                    "memory-curator",
                    "create",
                    str(self.folder),
                    "--stage",
                    "plan",
                    "--request",
                    "a reel about pushups",
                ],
            ),
            patch.object(cli.subprocess, "run") as run,
        ):
            run.return_value.returncode = 0
            self.assertEqual(cli.main(), 0)
            self.assertIn("--request=a reel about pushups", run.call_args.args[0])
            self.assertIn("--stage", run.call_args.args[0])

    def test_scoped_pipeline(self):
        from unittest.mock import Mock

        from memory_curator_engine import automatic as auto

        source = Mock(suffix=".jpg")
        source.stat.return_value = Mock(st_size=100, st_mtime_ns=1, st_ctime_ns=1)
        report = {
            "sources": {"photo.jpg": {"kind": "photo", "status": "candidate"}},
            "similar_pairs": [],
            "warnings": [],
        }
        book = {"root": str(self.folder), "complete": [{"photos": ["photo.jpg"]}]}
        with (
            patch.object(auto, "inputs", return_value=[source]),
            patch.object(auto, "timeline", return_value=({"photo.jpg": {}}, [])),
            patch.object(auto.selection, "audit", return_value=report),
            patch.object(
                auto.observations,
                "observe",
                return_value={"warnings": [], "sources": {}},
            ),
            patch.object(auto.editorial, "contact_sheets"),
            patch.object(auto.books, "propose", return_value=book),
            patch.object(auto.books, "run") as books,
            patch.object(auto.editorial, "record_review") as review,
            patch.object(auto, "render_reel", side_effect=AssertionError),
            patch.object(auto, "render_documentary", side_effect=AssertionError),
            patch.object(auto.archive, "build", side_effect=AssertionError),
        ):
            auto.create(
                self.folder,
                self.folder,
                only="albums",
                stage="plan",
                reuse_analysis=True,
            )
            (plan,) = (self.folder / ".hikes").glob("auto-*")
            contracts.write(plan / "request.json", resolve("a photo album"))
            auto.create(
                self.folder,
                self.folder,
                only="albums",
                stage="review",
                reuse_analysis=True,
            )
            self.assertEqual(books.call_count, 1)
            self.assertEqual(books.call_args.args[1].editions, ("short",))
            self.assertEqual(set(review.call_args.args[1]), {"Highlights.pdf"})

    def test_album_outputs(self):
        self.save(
            "albums/book.json", {"cover": ["a"], "short": ["a"], "complete": ["a"]}
        )
        payload = {"product": "albums", "first_cut": False}
        for edition, name in [
            ("short", "Highlights.pdf"),
            ("complete", "Complete.pdf"),
        ]:
            self.save("request.json", {"product": "albums", "edition": edition})
            narrative(self.folder, payload, {name: None})
            with self.assertRaises(Hold):
                narrative(self.folder, payload, {name: None, "movie.mp4": None})

    def test_two_day_selection(self):
        videos = {}
        sources = {}
        moments = {}
        for day, key in enumerate(["a", "b", "c"], 1):
            videos[key] = {
                "kind": "video",
                "status": "candidate",
                "sha256": key,
                "duration_seconds": 10,
            }
            sources[key] = {"day": str(day), "key": key, "duration": 10}
            moments[key] = {
                "file": key,
                "key": key,
                "day": str(day),
                "start": 0,
                "end": 3,
            }
        self.save("selection.json", {"sources": videos})
        self.save("knowledge.json", {"sources": sources, "moments": moments})
        self.save("request.json", resolve("reel about pushups"))
        scenario.initialize(self.folder)
        catalog = contracts.plan(self.folder, "reels", "snapshot")
        proposal = contracts.load(self.folder / "story-proposal.json")
        with self.assertRaisesRegex(Hold, "scenario_review_required"):
            scenario.validate(self.folder)
        proposal.update(
            mode="reviewed",
            editor="fixture",
            reviewed_sources={"a": ["a"], "b": [], "c": ["c"]},
            observations={"a": "first rep", "c": "last rep"},
            alternatives=[
                {"beats": ["c", "a"], "rationale": "strongest opening"},
                {"beats": ["a", "c"], "rationale": "chronological"},
            ],
        )
        self.save("story-proposal.json", proposal)
        self.save(
            "stories.json",
            {
                "ranked": [
                    {"title": "Training", "beats": [["c", "open"], ["a", "finish"]]}
                ]
            },
        )
        edit = {"title": "Training", "shots": {"a": {}, "c": {}}}
        self.save("reels/01/edit.json", edit)
        self.assertEqual(scenario.validate(self.folder)["shots"], 2)
        from memory_curator_engine.selection import validate_plans

        self.save("settings.json", {"input": str(self.folder)})
        validate_plans(
            self.folder,
            self.folder,
            {"sources": videos},
            False,
            True,
            False,
            scenario=True,
        )
        self.assertEqual(
            contracts.load(self.folder / "coverage.json")["selections"],
            {"Training": ["c", "a"]},
        )
        self.assertFalse(
            contracts.compile_plan(
                self.folder, "reels", "snapshot", catalog["revision"]
            )
        )
        self.assertIs(
            contracts.load(self.folder / "reels/01/edit.json")["landscape"], False
        )
        self.assertEqual(
            [
                s["day"]
                for s in contracts.load(self.folder / "render-plan.json")["shots"]
            ],
            ["3", "1"],
        )
        self.assertEqual(
            len(contracts.load(self.folder / "compiled-critique.json")["alternatives"]),
            2,
        )
        for review, reason in [
            ({"a": [], "b": [], "c": []}, "no_confirmed_matches"),
            ({"a": ["c"], "b": [], "c": []}, "invalid_scenario_match"),
            ({"a": ["a"], "c": ["c"]}, "scenario_review_required"),
            ({"a": ["a"], "b": ["b"], "c": ["c"]}, "scenario_evidence_required"),
        ]:
            self.save("story-proposal.json", {**proposal, "reviewed_sources": review})
            with self.assertRaisesRegex(Hold, reason):
                scenario.validate(self.folder)
