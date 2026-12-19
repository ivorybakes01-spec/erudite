"""Regression checks for fact/idea references in discourse."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import WorkingContext


class DiscourseFactReferenceTests(unittest.TestCase):
    def test_this_can_reference_a_previous_fact(self) -> None:
        results = WorkingContext().process(
            "Dogs are fascinating animals. They have excellent hearing. "
            "This makes them useful."
        )

        result = results[-1]
        reference = result.references[0]
        self.assertEqual(reference.kind, "fact")
        self.assertEqual(reference.status, "RESOLVED")
        self.assertIsNotNone(reference.candidates[0].fact)
        self.assertEqual(reference.candidates[0].fact.sentence_index, 2)
        self.assertIsNone(result.triple)
        self.assertIn("prior fact selected", "\n".join(result.trace))

    def test_this_with_multiple_recent_facts_exposes_candidates(self) -> None:
        result = WorkingContext().process(
            "A dog is an animal. The dog was hungry. This changed everything."
        )[-1]

        reference = result.references[0]
        self.assertEqual(reference.kind, "fact")
        self.assertEqual(reference.status, "AMBIGUOUS")
        self.assertEqual(len(reference.candidates), 2)
        self.assertTrue(all(candidate.fact is not None for candidate in reference.candidates))

    def test_this_without_prior_facts_is_unknown(self) -> None:
        result = WorkingContext().process("This matters.")[0]

        self.assertEqual(result.references[0].kind, "fact")
        self.assertEqual(result.references[0].status, "UNKNOWN")
        self.assertIsNone(result.triple)


if __name__ == "__main__":
    unittest.main()
