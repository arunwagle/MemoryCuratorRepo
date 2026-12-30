"""Isolated accounting tests with no media or external services."""

from datetime import date
from uuid import uuid4

from test_local_storage import ClusterCase

from memory_curator_engine.studio.storage import Store, install
from memory_curator_engine.studio.usage_db import deliveries, save, selector, summarize


class UsageDb(ClusterCase):
    def test_history(self):
        runtime = self.application()
        install(self.pg)
        store = Store(runtime, uuid4())
        key = uuid4()
        sample = {
            "run_id": key.hex,
            "products": ["reels"],
            "turns": 1,
            "groups": [
                {
                    "model": "gpt-6.3-astra",
                    "tier": 0,
                    "input": 1000,
                    "cached_input": 1000,
                    "output": 40,
                    "day": "2026-01-31",
                },
                {
                    "model": "gpt-6.3-astra",
                    "tier": 0,
                    "input": 500,
                    "cached_input": 0,
                    "output": 100,
                    "day": "2026-02-01",
                },
            ],
        }
        save(store, [sample])
        self.assertEqual(deliveries(store), [])
        store.append(key, "reels", 1, "delivered", {})
        store.append(key, "edition-abc", 1, "exported", {"number": 5})
        rows = deliveries(store)
        today = date(2026, 2, 1)
        self.assertIsNone(summarize(rows, "last", today)["api_equivalent_usd"])
        save(store, [sample, sample])
        rows = deliveries(store)
        self.assertEqual(len(rows), 1)
        self.assertFalse(deliveries(Store(runtime, uuid4())))
        for question in (
            "last",
            "What was the cost of my last run?",
            f"cost of run {key}",
            key.hex[:8],
            "edition 05",
        ):
            report = summarize(rows, question, today)
            self.assertEqual(report["api_equivalent_usd"], "$0.018")
            self.assertEqual(report["runs"][0]["run_id"], key.hex)
        self.assertEqual(
            summarize(rows, "last month", today)["api_equivalent_usd"], "$0.01"
        )
        self.assertEqual(
            summarize(rows, "today", today)["api_equivalent_usd"], "$0.008"
        )
        self.assertEqual(len(summarize(rows, "monthly", today)["periods"]), 2)
        self.assertEqual(len(summarize(rows, "daily", today)["periods"]), 2)
        self.assertEqual(selector("yesterday", today), ("daily", "2026-01-31"))
        with self.assertRaises(ValueError):
            selector("drop table", today)
