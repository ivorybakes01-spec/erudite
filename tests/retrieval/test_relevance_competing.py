"""Measurement cases where relevance signals disagree.

These tests intentionally document current behavior. They do not prescribe
an improved scoring model or alter retrieval implementation.
"""

from __future__ import annotations

import unittest

from eru.runtime.discourse import WorkingContext
from eru.language.parser import Triple


class CompetingRelevanceMeasurements(unittest.TestCase):
    def setUp(self) -> None:
        self.context = WorkingContext()
        self.context.process(
            "A dog entered the house. The dog has brown fur. "
            "A cat chased a mouse. The dog ate food. "
            "The mouse was afraid. The dog slept. "
            "The house had a window. The window was open."
        )

    def test_direct_entity_match_beats_recency(self) -> None:
        results = self.context.retrieve_relevant(entity="DOG")

        self.assertEqual(results[0].fact.triple.subject, "DOG")
        self.assertTrue(all("DOG" in {
            item.fact.triple.subject, item.fact.triple.obj
        } for item in results))
        self.assertGreater(results[0].score, results[-1].score)

    def test_recency_orders_same_entity_facts(self) -> None:
        results = self.context.retrieve_relevant(entity="DOG")
        facts = [item.fact.triple for item in results]

        # All direct DOG matches receive the same entity signal; recency
        # currently decides their relative order.
        self.assertEqual(facts[0].subject, "DOG")
        self.assertEqual(facts[0].obj, "SLEPT")
        self.assertEqual(facts[-1].obj, "HOUSE")
        self.assertTrue(any("recency" in reason for reason in results[0].reasons))

    def test_relation_continuity_is_a_secondary_signal(self) -> None:
        current = Triple("DOG", "HAS_PROPERTY", "HUNGRY")
        results = self.context.retrieve_relevant(
            entity="DOG", relation="HAS_PROPERTY", current=current
        )

        brown = next(item for item in results if item.fact.triple.obj == "BROWN")
        house = next(item for item in results if item.fact.triple.obj == "HOUSE")
        self.assertIn("relation matches HAS_PROPERTY", brown.reasons)
        self.assertIn("relation matches HAS_PROPERTY: no", house.reasons)
        self.assertGreater(brown.score, house.score)

    def test_shared_entity_requires_an_explicit_current_query(self) -> None:
        current = Triple("DOG", "DOES", "HOUSE")
        results = self.context.retrieve_relevant(current=current)

        house = next(item for item in results if item.fact.triple.obj == "HOUSE")
        self.assertIn("shares entity DOG", house.reasons)
        # Current retrieval follows one shared entity hop only; it does not
        # recursively flood through HOUSE's relation to another entity.
        self.assertNotIn(
            ("WINDOW", "HAS_PROPERTY", "A"),
            {(item.fact.triple.subject, item.fact.triple.relation, item.fact.triple.obj)
             for item in results},
        )

    def test_weakly_connected_facts_can_still_enter_the_candidate_set(self) -> None:
        current = Triple("DOG", "DOES", "HOUSE")
        results = self.context.retrieve_relevant(current=current)

        # The current implementation does not spread through an indirect
        # HOUSE -> WINDOW connection.
        self.assertFalse(any(
            item.fact.triple.subject == "WINDOW" for item in results
        ))

    def test_all_context_remains_retained_after_competing_retrievals(self) -> None:
        before = len(self.context.facts)
        self.context.retrieve_relevant(entity="DOG")
        self.context.retrieve_relevant(current=Triple("DOG", "DOES", "HOUSE"))

        self.assertEqual(len(self.context.facts), before)


if __name__ == "__main__":
    unittest.main()
