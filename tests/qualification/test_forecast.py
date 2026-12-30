"""Preflight must complete before private services or any paid work."""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from memory_curator_engine.studio.forecast import decision, forecast
from memory_curator_engine.studio.run_budget import CENT

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import private_studio


class ForecastTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        (self.folder / "private.mov").touch()
        (self.folder / "photo.JPG").touch()
        output = self.folder / "MemoryCurator Output"
        output.mkdir()
        (output / "old.mp4").touch()

    def quote(self, **options):
        return forecast(self.folder, product="reels", **options)

    def test_scoped_offline_estimate_and_shared_work(self):
        q = self.quote()
        self.assertEqual((q["photos"], q["videos"]), (0, 1))
        self.assertNotIn("private.mov", json.dumps(q))
        self.assertIn("reference", q["model_basis"])
        self.assertGreater(q["expected"]["tokens_nano_usd"], 0)
        self.assertGreater(
            q["planning_upper"]["tokens_nano_usd"], q["expected"]["tokens_nano_usd"]
        )
        self.assertFalse(q["paid_execution_enabled"])
        many = forecast(self.folder, revisions=1)
        names = [r["stage"] for r in many["expected"]["requests"]]
        self.assertEqual(names.count("planning"), 1)
        self.assertEqual(names.count("source review"), 1)
        self.assertEqual(names.count("reels"), 2)
        self.assertEqual(names.count("albums"), 2)
        self.assertGreater(
            q["expected"]["input_tokens"],
            self.quote(reel=1)["expected"]["input_tokens"],
        )

    def test_models_and_direct_fees_once(self):
        options = {"model": "gpt-5.4", "review_model": "gpt-6.2-sol", "revisions": 2}
        q = self.quote(**options, other_api_cents=123)
        for tier in ("expected", "planning_upper"):
            lines = q[tier]["requests"]
            self.assertEqual({r["model"] for r in lines}, {"gpt-5.4", "gpt-6.2-sol"})
            self.assertEqual(
                q[tier]["minimum_total_cents"]
                - self.quote(**options)[tier]["minimum_total_cents"],
                123,
            )
            self.assertEqual(q[tier]["other_api_usd"], "$1.23")
            self.assertTrue(
                all(r["items"]["cached_input"]["tokens"] == 0 for r in lines)
            )
        self.assertGreater(q["expected"]["tokens_nano_usd"], CENT)

    def test_approval_bound_to_quote_and_exact_cap(self):
        total = self.quote()["minimum_total_cents"]
        self.assertEqual(self.quote(budget_cents=total)["decision"], "within_estimate")
        low = total - 1
        q = self.quote(budget_cents=low)
        self.assertEqual(q["shortfall_cents"], 1)
        self.assertEqual(decision(q, None), "approve_increase_or_abort")
        self.assertEqual(decision(q, q["quote_id"]), "approved_increase")
        self.assertFalse(q["paid_execution_enabled"])
        self.assertEqual(
            self.quote(budget_cents=1001)["decision"], "approve_increase_or_abort"
        )
        for changes in (
            {"revisions": 1},
            {"other_api_cents": 1},
            {"model": "gpt-5.4"},
            {"request": {"topic": "hiking"}},
        ):
            with self.assertRaisesRegex(ValueError, "quote_changed"):
                decision(self.quote(budget_cents=low, **changes), q["quote_id"])
        (self.folder / "more.mov").touch()
        with self.assertRaisesRegex(ValueError, "quote_changed"):
            decision(self.quote(budget_cents=low), q["quote_id"])

    def launch(self, *flags):
        stdout, stderr = io.StringIO(), io.StringIO()
        argv = [
            "private_studio.py",
            "create",
            str(self.folder),
            "--request",
            "a reel of pushups",
            *flags,
        ]
        with (
            patch.object(sys, "argv", argv),
            patch.object(private_studio.host, "supported", return_value=True),
            patch.object(private_studio, "TARGET", "darwin"),
            patch.object(
                private_studio.host, "studio_home", return_value=self.folder / "state"
            ),
            patch.object(
                private_studio, "load_lock", side_effect=AssertionError("started setup")
            ),
            redirect_stdout(stdout),
            redirect_stderr(stderr),
        ):
            result = private_studio.main()
        return result, json.loads(stdout.getvalue()), stderr.getvalue()

    def test_quote_and_held_run_never_reach_setup(self):
        code, q, display = self.launch("--quote-only")
        self.assertEqual(code, 0)
        self.assertIn("Whole-run estimate", display)
        self.assertTrue(q["focused_reel"])
        for stage in ("plan", "review", "deliver"):
            code, held, display = self.launch("--stage", stage, "--budget-cents", "0")
            self.assertEqual(code, 3)
            self.assertIn("or abort?", display)
            self.assertEqual(held["decision"], "approve_increase_or_abort")
        for flags in (
            ("--pricing-model", "unknown"),
            ("--extra-edits", "-1"),
            ("--other-api-cents", "-5"),
            ("--approve-quote", "stale"),
        ):
            code, held, _ = self.launch(*flags)
            self.assertEqual((code, held["state"]), (3, "held"))
