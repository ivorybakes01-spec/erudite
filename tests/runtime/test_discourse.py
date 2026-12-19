"""Focused regression checks for the temporary discourse context."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import WorkingContext


class DiscourseContextTests(unittest.TestCase):
    def test_meaning_accumulates_across_three_sentences(self) -> None:
        context = WorkingContext()
        results = context.process(
            "A dog entered the house. The dog was hungry. It ate some food."
        )

        self.assertEqual(results[0].triple.subject, "DOG")
        self.assertEqual(results[1].triple, results[1].raw_triple)
        self.assertEqual(results[1].triple.relation, "HAS_PROPERTY")
        self.assertEqual(results[2].references[0].chosen, "DOG")
        self.assertEqual(results[2].triple.subject, "DOG")
        self.assertEqual(results[2].triple.obj, "FOOD")
        self.assertTrue(results[2].relevant_facts)

    def test_competing_referents_remain_ambiguous(self) -> None:
        result = WorkingContext().process("A dog saw a cat. It ran.")[1]

        self.assertEqual(result.references[0].status, "AMBIGUOUS")
        self.assertIsNone(result.triple)
        self.assertEqual(
            {candidate.concept for candidate in result.references[0].candidates},
            {"DOG", "CAT"},
        )

    def test_reset_discards_temporary_facts_and_entities(self) -> None:
        context = WorkingContext()
        context.process("A dog can bark.")
        context.reset()
        result = context.process("It can bark.")[0]

        self.assertEqual(result.references[0].status, "UNKNOWN")
        self.assertIsNone(result.triple)
        self.assertEqual(context.facts, [])

    def test_context_does_not_create_permanent_memory(self) -> None:
        context = WorkingContext()
        context.process("A dog can bark. It can run.")

        self.assertEqual(len(context.facts), 2)
        self.assertFalse(hasattr(context, "graph"))
        self.assertFalse(hasattr(context, "memory"))


if __name__ == "__main__":
    unittest.main()
