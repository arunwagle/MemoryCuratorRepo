"""Synthetic offers only. No provider SDK, key, account or live rate lookups."""

import unittest
from dataclasses import replace

from memory_curator_engine.operations.costs import (
    Offer,
    PriceCard,
    Units,
    Work,
    estimate,
)


class CostContracts(unittest.TestCase):
    def setUp(self):
        self.scene = Work(
            "selection",
            "vision",
            80,
            (Units("frames", 10, 20, 30, 5),),
            retries=1,
            revisions=1,
        )
        self.qa = Work(
            "qa", "review", 90, (Units("input", 5, 10, 15), Units("output", 1, 2, 3))
        )
        self.cheap = Offer("vision", "synthetic-low", 75, (("frames", 1),))
        self.standard = Offer(
            "vision", "synthetic-standard", 85, (("frames", 2_000_000),)
        )
        self.premium = Offer(
            "vision", "synthetic-premium", 95, (("frames", 8_000_000),)
        )
        self.review = Offer(
            "review",
            "synthetic-review",
            90,
            (("input", 1_000_000), ("output", 5_000_000)),
        )
        self.card = PriceCard(
            "openai",
            "synthetic-v1",
            100,
            200,
            (self.premium, self.cheap, self.standard, self.review),
        )
        self.kw = {
            "scope": "a" * 64,
            "work": (self.scene, self.qa),
            "card": self.card,
            "provider": "openai",
            "permitted": frozenset(o.model for o in self.card.offers),
            "expected_stages": frozenset({"selection", "qa"}),
            "now": 150,
        }

    def quote(self, **changes):
        return estimate(**(self.kw | changes))

    def test_preflight_separates_range_bound_ceiling_and_grant(self):
        q = self.quote()
        self.assertEqual(q.lines[0].model, self.standard.model)
        self.assertEqual(q.lines[0].avoided, 40_000_000)
        self.assertEqual(
            (q.low, q.high, q.maximum), (20_000_000, 140_000_000, 230_000_000)
        )
        preview = q.review(150_000_000)
        self.assertEqual(preview["estimated_usd"], ["$0.02", "$0.14"])
        self.assertEqual(preview["bounded_usd"], "$0.23")
        self.assertFalse(preview["proposal_covers_bound"])
        self.assertTrue(q.review(230_000_000)["proposal_covers_bound"])
        self.assertFalse(q.review(230_000_000)["paid_execution_enabled"])
        self.assertIsNone(q.review()["proposed_ceiling_usd"])
        for ceiling in (-1, True, 229_999_999):
            with self.assertRaises(ValueError):
                q.review(ceiling)

    def test_changed_plan_evidence_prices_or_allowlist_requires_new_review(self):
        q = self.quote()
        self.assertEqual(self.quote(now=151), q)
        for changes in (
            {"scope": "b" * 64},
            {"card": replace(self.card, version="other")},
            {"work": (replace(self.scene, retries=2), self.qa)},
            {
                "work": (
                    replace(self.scene, units=(Units("frames", 10, 20, 30, 0),)),
                    self.qa,
                )
            },
            {"permitted": frozenset({self.premium.model, self.review.model})},
        ):
            self.assertNotEqual(q.scope_sha256, self.quote(**changes).scope_sha256)

    def test_missing_qa_or_unpriced_work_cannot_pass(self):
        for changes in (
            {"work": (self.scene,)},
            {"work": (self.qa, self.qa)},
            {"work": ()},
            {"provider": "other"},
            {"permitted": frozenset()},
            {"now": 200},
            {"now": 99},
            {
                "card": replace(
                    self.card, offers=(self.standard, self.review, self.review)
                )
            },
            {"card": replace(self.card, offers=(self.cheap, self.review))},
            {
                "card": replace(
                    self.card,
                    offers=(self.standard, replace(self.review, rates=(("input", 1),))),
                )
            },
            {
                "card": replace(
                    self.card,
                    offers=(
                        replace(self.standard, rates=(("frames", 0),)),
                        self.review,
                    ),
                )
            },
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.quote(**changes)
        for bad in (
            replace(self.scene, retries=-1),
            replace(self.scene, revisions=True),
            replace(self.scene, units=()),
            replace(self.scene, units=(Units("frames", 1, 2, 3, 2),)),
            replace(self.scene, units=(Units("frames", 1, 4, 2),)),
            replace(self.scene, units=(Units("frames", 1, 2, None),)),
        ):
            with self.assertRaises(ValueError):
                self.quote(work=(bad, self.qa))

    def test_validated_reuse_and_subcent_costs(self):
        reusable = replace(self.scene, units=(Units("frames", 5, 5, 5, 5),))
        q = self.quote(work=(reusable, self.qa))
        self.assertEqual(q.lines[0].maximum, 0)
        self.assertEqual(q.maximum, q.lines[1].maximum)
        tiny = replace(self.cheap, quality=85)
        card = replace(self.card, offers=(tiny, self.review))
        self.assertEqual(
            self.quote(card=card).review()["stages"][0]["bounded_usd"], "$0.01"
        )
