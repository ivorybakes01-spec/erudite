"""Regression checks for explicit sentence-to-sentence relations."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import WorkingContext


class DiscourseRelationTests(unittest.TestCase):
    def test_explicit_connectives_create_temporary_links(self) -> None:
        context = WorkingContext()
        results = context.process(
            "The dog was hungry. Therefore, it ate. "
            "However, it did not rest. Then it slept."
        )

        self.assertEqual(
            [relation.relation for relation in context.discourse_relations],
            ["CONSEQUENCE", "CONTRAST", "SEQUENCE"],
        )
        self.assertEqual(context.discourse_relations[0].from_sentence, 1)
        self.assertEqual(context.discourse_relations[0].to_sentence, 2)
        self.assertEqual(context.discourse_relations[0].marker, "therefore")
        self.assertTrue(any("DISCOURSE:" in line for line in results[1].trace))

    def test_because_points_from_current_sentence_to_prior_sentence(self) -> None:
        context = WorkingContext()
        context.process("The dog was tired. It had been running because it was tired.")

        relation = context.discourse_relations[0]
        self.assertEqual(relation.relation, "CAUSE")
        self.assertEqual(relation.from_sentence, 2)
        self.assertEqual(relation.to_sentence, 1)
        self.assertEqual(relation.marker, "because")

    def test_unmarked_adjacency_is_unknown(self) -> None:
        context = WorkingContext()
        context.process("The dog was hungry. It ate.")

        self.assertEqual(context.discourse_relations, [])

    def test_relations_are_not_permanent_facts(self) -> None:
        context = WorkingContext()
        context.process("The dog was hungry. Therefore, it ate.")

        self.assertEqual(len(context.discourse_relations), 1)
        self.assertFalse(any(fact.triple.relation == "CONSEQUENCE"
                             for fact in context.facts))


if __name__ == "__main__":
    unittest.main()
