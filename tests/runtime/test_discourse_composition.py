"""Composition experiments for the complete temporary discourse pipeline."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import WorkingContext


class DiscourseCompositionTests(unittest.TestCase):
    def test_references_facts_and_relations_compose(self) -> None:
        context = WorkingContext()
        results = context.process(
            "A dog entered the house. It was hungry. Therefore, it ate some food."
        )

        first, second, third = results
        self.assertEqual(first.triple.subject, "DOG")
        self.assertIn(second.references[0].status, {"RESOLVED", "AMBIGUOUS"})
        if second.references[0].status == "RESOLVED":
            self.assertEqual(second.references[0].chosen, "DOG")
            self.assertEqual(second.triple.subject, "DOG")
            self.assertEqual(second.triple.relation, "HAS_PROPERTY")
            self.assertEqual(second.triple.obj, "HUNGRY")
        else:
            self.assertIn(
                "DOG",
                {candidate.concept for candidate in second.references[0].candidates},
            )
        self.assertIn(third.references[0].status, {"RESOLVED", "AMBIGUOUS"})
        if third.references[0].status == "RESOLVED":
            self.assertEqual(third.references[0].chosen, "DOG")
            self.assertEqual(third.triple.subject, "DOG")
            self.assertEqual(third.triple.obj, "FOOD")
        self.assertEqual(third.discourse_relation.relation, "CONSEQUENCE")
        self.assertEqual(third.discourse_relation.marker, "therefore")
        self.assertIn(
            "HOUSE",
            {fact.triple.obj for fact in third.relevant_facts},
        )

    def test_ambiguity_propagates_through_consequence(self) -> None:
        context = WorkingContext()
        results = context.process(
            "A dog entered the house. A cat was already there. "
            "It was hungry. Therefore, it ate."
        )

        ambiguous, consequence = results[-2:]
        self.assertEqual(ambiguous.references[0].status, "AMBIGUOUS")
        self.assertIsNone(ambiguous.triple)
        self.assertEqual(consequence.references[0].status, "AMBIGUOUS")
        self.assertIsNone(consequence.triple)
        self.assertEqual(consequence.discourse_relation.relation, "CONSEQUENCE")
        self.assertEqual(
            {"DOG", "CAT"}.issubset(
                {candidate.concept for candidate in consequence.references[0].candidates}
            ),
            True,
        )

    def test_reset_prevents_cross_passage_reference(self) -> None:
        context = WorkingContext()
        context.process("A dog entered the house. It was hungry.")
        context.reset()

        result = context.process("It ate some food.")[0]

        self.assertEqual(result.references[0].status, "UNKNOWN")
        self.assertIsNone(result.triple)
        self.assertEqual(context.entities, [])
        self.assertEqual(context.facts, [])
        self.assertEqual(context.discourse_relations, [])


if __name__ == "__main__":
    unittest.main()
