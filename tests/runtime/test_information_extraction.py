"""Focused passage-level extraction and filtering checks."""

from __future__ import annotations

import unittest

from eru.runtime.information_extraction import (
    DISCOURSE_ONLY,
    EXTRACTABLE_CONTEXTUAL,
    EXTRACTABLE_DIRECT,
    PassageExtractor,
    UNRESOLVED,
)


class InformationExtractionTests(unittest.TestCase):
    def test_filters_a_composed_passage_without_persisting_it(self) -> None:
        result = PassageExtractor().extract(
            "A dog can bark. It was hungry. Therefore, it can run."
        )

        self.assertEqual(
            [candidate.disposition for candidate in result.candidates],
            [EXTRACTABLE_DIRECT, EXTRACTABLE_CONTEXTUAL, EXTRACTABLE_CONTEXTUAL],
        )
        self.assertEqual(
            [candidate.triple.subject for candidate in result.extractable],
            ["DOG", "DOG", "DOG"],
        )
        self.assertEqual(len(result.context.facts), 3)

    def test_ambiguity_blocks_fact_promotion_but_relation_survives(self) -> None:
        result = PassageExtractor().extract(
            "A dog entered the house. A cat was already there. "
            "It was hungry. Therefore, it ate."
        )

        self.assertEqual(result.candidates[-2].disposition, UNRESOLVED)
        self.assertEqual(result.candidates[-1].disposition, UNRESOLVED)
        self.assertEqual(len(result.extractable), 2)
        self.assertEqual(result.context.discourse_relations[0].relation, "CONSEQUENCE")

    def test_discourse_structure_is_not_extracted_as_a_world_fact(self) -> None:
        result = PassageExtractor().extract(
            "A dog can bark. Therefore, it can run."
        )

        # The relation is retained in context, while the unresolved pronoun
        # prevents the second sentence from becoming a permanent candidate.
        self.assertEqual(result.candidates[1].disposition, EXTRACTABLE_CONTEXTUAL)
        self.assertNotEqual(result.candidates[1].disposition, DISCOURSE_ONLY)
        self.assertEqual(len(result.context.discourse_relations), 1)


if __name__ == "__main__":
    unittest.main()
