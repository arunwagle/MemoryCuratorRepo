"""Offline token forecasts and exact spending boundaries."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from memory_curator_engine.studio.run_budget import CENT, budget
from memory_curator_engine.studio.token_cost import estimate


def request(total, output, cached=0, model="gpt-5.4"):
    return {
        "model": model,
        "usage": {
            "input_tokens": total,
            "output_tokens": output,
            "input_tokens_details": {"cached_tokens": cached},
        },
    }


class TokenCostTests(unittest.TestCase):
    def test_cache_is_included_and_other_api_once(self):
        price = estimate(
            {
                "requests": [request(100000, 10000, 20000)],
                "other_api_nano_usd": 790000000,
            }
        )
        self.assertEqual(price["tokens_usd"], "$0.355")
        self.assertEqual(price["estimated_total_usd"], "$1.145")
        self.assertEqual(price["minimum_total_cents"], 115)
        self.assertEqual(price["non_token_cap_cents"], 964)
        self.assertEqual(price["remaining_cents"], 885)
        self.assertFalse(price["paid_execution_enabled"])

    def test_context_tiers_per_request_and_exact_threshold(self):
        exact = {"requests": [request(200000, 0)] * 20}
        self.assertEqual(estimate(exact)["decision"], "within_estimate")
        above = estimate({**exact, "other_api_nano_usd": 1})
        self.assertEqual(above["shortfall_cents"], 1)
        self.assertEqual(above["decision"], "approve_increase_or_abort")
        items = estimate({"requests": [request(272000, 1), request(272001, 1)]})[
            "requests"
        ]
        self.assertEqual([x["context"] for x in items], ["short", "long"])

    def test_unpriced_or_invalid_input_fails_closed(self):
        for bad in [
            request(1, 2, 2),
            request(-1, 0),
            request(1, False),
            request(1, 2, model="unknown"),
            dict(request(1, 1), service_tier="priority"),
        ]:
            with self.assertRaises(ValueError):
                estimate({"requests": [bad]})

    def test_text_upper_bound_does_not_echo_input(self):
        text = "Private café"
        price = estimate(
            {
                "requests": [
                    {"model": "gpt-5.4", "input_text": text, "max_output_tokens": 512}
                ]
            }
        )
        self.assertEqual(price["input_tokens"], len(text.encode()))
        self.assertEqual(price["output_tokens"], 512)
        self.assertNotIn(text, str(price))

    def test_run_enforces_increase_and_persists_original_cap_on_abort(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            run = "d" * 32
            first = SimpleNamespace(scope_sha256="a" * 64, maximum=1000 * CENT)
            extra = SimpleNamespace(scope_sha256="b" * 64, maximum=1)
            budget(root, first, run, None, reserve=True)
            for proposed in (None, 1001):
                with self.assertRaisesRegex(ValueError, "approval_required"):
                    budget(root, extra, run, proposed, reserve=True)
            self.assertEqual(budget(root, extra, run, None)["approved_cents"], 1000)
            budget(root, extra, run, 1001, reserve=True, approve_increase=True)
            self.assertEqual(budget(root, extra, run, None)["approved_cents"], 1001)
