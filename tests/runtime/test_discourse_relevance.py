"""Relevance and topic-competition experiments for discourse context."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import WorkingContext


class DiscourseRelevanceTests(unittest.TestCase):
    def test_topic_survives_irrelevant_entities(self) -> None:
        result = WorkingContext().process(
            "A dog entered the house. The walls were painted blue. "
            "The kitchen had three chairs. The dog was hungry. It ate some food."
        )[-1]

        self.assertEqual(result.references[0].status, "RESOLVED")
        self.assertEqual(result.references[0].chosen, "DOG")
        self.assertIn("current discourse topic", result.references[0].candidates[0].reasons)

    def test_competing_topic_evidence_stays_inspectable(self) -> None:
        result = WorkingContext().process(
            "A dog chased a cat. The cat climbed a tree. It was scared."
        )[-1]

        self.assertEqual(result.references[0].status, "AMBIGUOUS")
        self.assertIsNone(result.triple)
        self.assertGreaterEqual(len(result.references[0].candidates), 2)
        self.assertTrue(all(candidate.reasons for candidate in result.references[0].candidates))

    def test_equal_singular_entities_are_not_collapsed_to_latest_mention(self) -> None:
        result = WorkingContext().process(
            "A dog entered the house. The dog was hungry. "
            "The house was large. It ate."
        )[-1]

        self.assertEqual(result.references[0].status, "AMBIGUOUS")
        self.assertIsNone(result.triple)
        self.assertEqual(
            {candidate.concept for candidate in result.references[0].candidates},
            {"DOG", "HOUSE"},
        )


if __name__ == "__main__":
    unittest.main()
