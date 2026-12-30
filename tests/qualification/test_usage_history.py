"""No live chat or accounts. Synthetic turn counters and local receipt fixtures."""

import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from memory_curator_engine.studio.forecast import forecast, summary
from memory_curator_engine.studio.usage_history import (
    history,
    measured,
    register,
    retire,
)


class History(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.thread = str(uuid4())
        env = patch.dict(
            os.environ, {"CODEX_THREAD_ID": self.thread, "CODEX_HOME": str(self.root)}
        )
        env.start()
        self.addCleanup(env.stop)
        self.session = (
            self.root
            / "sessions/2026/12/29"
            / ("rollout-fixture-" + self.thread + ".jsonl")
        )
        self.session.parent.mkdir(parents=True)
        self.key = uuid4().hex
        self.tenant = self.root / "installation/studio" / uuid4().hex
        self.folder = self.tenant / self.key / "reels/.hikes/auto-test"
        self.folder.mkdir(parents=True)
        self.rev = "a" * 64
        (self.folder / "evidence-catalog.json").write_text(
            json.dumps({"revision": "c", "assets": {"private.mov": {"kind": "video"}}})
        )
        (self.folder.parents[1] / "approved").mkdir()
        (self.folder.parents[1] / "approved" / self.rev).touch()
        (self.tenant / "editions" / (self.key + "-reels")).mkdir(parents=True)
        self.record("turn_context", {"model": "gpt-6.3-astra"})

    def record(self, kind, data, turn="test"):
        event = {
            "type": kind,
            "timestamp": "2026-12-29T10:00:00Z",
            "payload": {"thread_id": self.thread, "turn_id": turn, **data},
        }
        with self.session.open("a") as out:
            out.write(json.dumps(event) + "\n")

    def usage(self):
        counts = {
            "input_tokens": 300000,
            "cached_input_tokens": 200000,
            "output_tokens": 5000,
            "total_tokens": 305000,
            "reasoning_output_tokens": 2500,
        }
        return {
            "response_id": "r",
            "model": "gpt-6.3-astra",
            "usage": counts,
            "turn_token_usage": counts.copy(),
            "day": "2026-12-29",
        }

    def test_redirected_report_only_settles_when_complete(self):
        self.record("token_usage_record", self.usage())
        for state in ("draft", "delivered"):
            row = {
                "state": state,
                "operation": self.key,
                "workspace": str(self.folder),
                "revision": self.rev,
            }
            register(self.root, json.dumps({"reels": row}).encode())
        self.assertFalse(history(self.root)[1])
        self.record("event_msg", {"type": "task_complete"})
        model, samples, new = history(self.root)
        self.assertEqual(model, "gpt-6.3-astra")
        self.assertEqual(len(new), 1)
        self.assertEqual(samples, new)
        self.assertEqual(samples[0]["groups"][0]["output"], 5000)
        self.assertEqual(samples[0]["groups"][0]["tier"], 1)
        self.assertNotIn("private.mov", json.dumps(new))
        (self.root / "private.mov").touch()
        quote = forecast(
            self.root, product="reels", rerender=True, samples=samples, host_model=model
        )
        self.assertEqual(quote["calibration"]["matching_runs"], 1)
        self.assertIn("cached input", summary(quote, "within_estimate"))
        self.assertEqual(len(quote["models"]), 2)
        for options in (
            {},
            {"rerender": True, "model": "gpt-5.4"},
            {"rerender": True, "reel": 1},
        ):
            self.assertFalse(
                forecast(self.root, product="reels", samples=samples, **options)[
                    "calibration"
                ]["matching_runs"]
            )
        projection = self.root / "budget-history/projection.json"
        projection.write_text(json.dumps(samples))
        projection.chmod(0o600)
        retire(self.root)
        self.assertFalse(history(self.root)[2])
        self.assertFalse(list(projection.parent.glob("pending-*")))

    def test_invalid_usage_is_never_training_data(self):
        for rows in (
            [],
            [self.usage()] * 2,
            [{**self.usage(), "turn_token_usage": {"input_tokens": 1}}],
            [{**self.usage(), "model": "unknown"}],
        ):
            with self.assertRaises(ValueError):
                measured(rows)

    def test_unlinked_turns_and_failed_commands_ignored(self):
        self.record("token_usage_record", self.usage())
        self.record(
            "event_msg",
            {
                "type": "item_completed",
                "item": {"type": "CommandExecution", "exit_code": 1},
            },
        )
        self.record("event_msg", {"type": "task_complete"})
        self.assertEqual(history(self.root)[1], [])
