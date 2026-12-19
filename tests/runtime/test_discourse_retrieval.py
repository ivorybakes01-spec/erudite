"""Experiments for explainable active-context retrieval."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import WorkingContext


class DiscourseRetrievalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.context = WorkingContext()
        self.context.process(
            "A dog entered the house. The dog was hungry. The walls were blue. "
            "A cat sat near the window. The window was open. "
            "The kitchen contained three chairs. The dog had brown fur. "
            "The cat was watching the garden. The dog ate some food. "
            "The chairs were made of wood. The garden contained flowers."
        )

    def test_entity_retrieval_prioritizes_matching_facts(self) -> None:
        results = self.context.retrieve_relevant(entity="DOG")

        self.assertTrue(results)
        self.assertTrue(all("DOG" in {r.fact.triple.subject, r.fact.triple.obj} for r in results))
        self.assertEqual(results[0].fact.triple.subject, "DOG")
        self.assertTrue(any("matches DOG" in reason for reason in results[0].reasons))

    def test_unrelated_facts_are_retained_but_not_active_candidates(self) -> None:
        all_facts = self.context.facts
        dog_facts = self.context.retrieve_relevant(entity="DOG")

        self.assertGreater(len(all_facts), len(dog_facts))
        dog_keys = {
            (result.fact.triple.subject, result.fact.triple.relation, result.fact.triple.obj)
            for result in dog_facts
        }
        self.assertFalse(any(
            (fact.triple.subject, fact.triple.relation, fact.triple.obj) in dog_keys
            and fact.triple.subject not in {"DOG"}
            and fact.triple.obj != "DOG"
            for fact in all_facts
        ))

    def test_relevance_explanation_exposes_negative_signals(self) -> None:
        explanation = self.context.explain_relevance(entity="DOG")

        self.assertIn("matches DOG", explanation)
        # A no-match explanation is available when comparing a current
        # sentence against facts with no shared entity.
        results = self.context.retrieve_relevant(entity="DOG", relation="IS_A")
        self.assertTrue(any("relation matches IS_A: no" in reason
                            for result in results for reason in result.reasons))

    def test_retrieval_does_not_delete_context(self) -> None:
        before = len(self.context.facts)
        self.context.retrieve_relevant(entity="DOG", limit=2)

        self.assertEqual(len(self.context.facts), before)


if __name__ == "__main__":
    unittest.main()
