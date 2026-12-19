"""Measurement-only tests for structured retrieval queries.

Assertions document current ranking behavior rather than an ideal answer.
"""

from __future__ import annotations

import unittest

from eru.runtime.discourse import InformationNeed, WorkingContext


class InformationNeedMeasurements(unittest.TestCase):
    def setUp(self) -> None:
        self.context = WorkingContext()
        self.context.process(
            "A dog entered the house. The dog was hungry. "
            "The house had a kitchen. A cat was outside. "
            "The dog ate food. The cat watched the dog. "
            "The dog had brown fur."
        )

    def test_unknown_object_slot_uses_subject_and_relation_signals(self) -> None:
        results = self.context.retrieve_for_query(
            InformationNeed(subject="DOG", relation="DOES")
        )

        self.assertTrue(results)
        self.assertTrue(any(item.fact.triple.obj == "FOOD" for item in results))
        self.assertTrue(all(
            "DOG" in {item.fact.triple.subject, item.fact.triple.obj}
            or "relation matches DOES" in item.reasons
            for item in results
        ))

    def test_same_subject_and_relation_compete_by_recency(self) -> None:
        results = self.context.retrieve_for_query(
            InformationNeed(subject="DOG", relation="DOES")
        )
        dog_does = [
            item for item in results
            if item.fact.triple.subject == "DOG"
            and item.fact.triple.relation == "DOES"
        ]

        self.assertGreaterEqual(len(dog_does), 2)
        self.assertEqual(dog_does[0].fact.triple.obj, "FOOD")
        self.assertTrue(any("recency" in reason for reason in dog_does[0].reasons))

    def test_same_relation_different_subject_can_enter_results(self) -> None:
        results = self.context.retrieve_for_query(
            InformationNeed(subject="DOG", relation="DOES")
        )
        cat_result = next(
            item for item in results
            if item.fact.triple.subject == "CAT"
            and item.fact.triple.relation == "DOES"
        )

        self.assertIn("relation matches DOES", cat_result.reasons)
        # CAT -> DOES -> DOG is treated as a direct DOG match because DOG
        # appears as the object, even though the query subject is DOG.
        self.assertIn("subject/object matches DOG", cat_result.reasons)

    def test_fully_specified_query_does_not_add_object_matching_signal(self) -> None:
        results = self.context.retrieve_for_query(
            InformationNeed(subject="DOG", relation="DOES", obj="FOOD")
        )
        food = next(item for item in results if item.fact.triple.obj == "FOOD")

        # Current retrieval has no object-specific scoring; FOOD is present
        # because it is a DOG fact and shares the requested relation.
        self.assertNotIn("object matches FOOD", food.reasons)
        self.assertIn("subject/object matches DOG", food.reasons)

    def test_query_with_no_direct_match_returns_structurally_related_candidates(self) -> None:
        results = self.context.retrieve_for_query(
            InformationNeed(subject="DOG", relation="NEEDS", obj="WATER")
        )

        self.assertTrue(results)
        self.assertTrue(all(
            "DOG" in {item.fact.triple.subject, item.fact.triple.obj}
            for item in results
        ))
        self.assertTrue(all(
            "relation matches NEEDS: no" in item.reasons
            for item in results
        ))

    def test_query_shape_is_inspectable_and_retrieval_is_non_mutating(self) -> None:
        query = InformationNeed(subject="DOG", relation="DOES")
        before = len(self.context.facts)
        results = self.context.retrieve_for_query(query)

        self.assertEqual(query.explain(), "subject=DOG relation=DOES object=?")
        self.assertTrue(results)
        self.assertEqual(len(self.context.facts), before)


if __name__ == "__main__":
    unittest.main()
