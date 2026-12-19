"""Structural query-satisfaction measurements after candidate retrieval."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import InformationNeed, WorkingContext
from eru.runtime.query_satisfaction import (
    DOES_NOT_SATISFY,
    NO_SATISFYING_FACT,
    QuerySatisfactionLayer,
)


class QuerySatisfactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.context = WorkingContext()
        self.context.process(
            "A dog entered the house. The dog ate food. "
            "A dog ate meat. A cat watched the dog. "
            "The dog was hungry."
        )
        self.layer = QuerySatisfactionLayer()

    def evaluate(self, query: InformationNeed):
        return self.layer.evaluate(self.context, query)

    def test_unknown_subject_with_known_relation(self) -> None:
        result = self.evaluate(InformationNeed(relation="DOES"))

        self.assertTrue(result.satisfying)
        self.assertTrue(all(
            candidate.triple.relation == "DOES"
            for candidate in result.satisfying
        ))

    def test_known_subject_with_unknown_relation(self) -> None:
        result = self.evaluate(InformationNeed(subject="DOG"))

        self.assertTrue(result.satisfying)
        self.assertTrue(all(
            candidate.triple.subject == "DOG"
            for candidate in result.satisfying
        ))

    def test_known_subject_and_relation_with_unknown_object(self) -> None:
        result = self.evaluate(InformationNeed(subject="DOG", relation="DOES"))

        self.assertEqual(
            {(candidate.triple.subject, candidate.triple.relation)
             for candidate in result.satisfying},
            {("DOG", "DOES")},
        )

    def test_fully_specified_query(self) -> None:
        result = self.evaluate(InformationNeed("DOG", "DOES", "FOOD"))

        self.assertEqual(len(result.satisfying), 1)
        self.assertEqual(result.satisfying[0].triple.obj, "FOOD")

    def test_wrong_subject_is_rejected(self) -> None:
        result = self.evaluate(InformationNeed("DOG", "DOES"))

        self.assertTrue(result.satisfying)
        rejected = next(candidate for candidate in result.candidates
                        if candidate.triple.subject == "CAT")
        self.assertEqual(rejected.status, DOES_NOT_SATISFY)
        self.assertTrue(any(
            "subject mismatch" in reason
            for reason in rejected.reasons
        ))

    def test_wrong_relation_is_rejected(self) -> None:
        result = self.evaluate(InformationNeed("DOG", "NEEDS"))

        self.assertEqual(result.status, NO_SATISFYING_FACT)
        self.assertTrue(any(
            "relation mismatch" in reason
            for candidate in result.candidates
            for reason in candidate.reasons
        ))

    def test_wrong_object_is_rejected(self) -> None:
        result = self.evaluate(InformationNeed("DOG", "DOES", "WATER"))

        self.assertEqual(result.status, NO_SATISFYING_FACT)
        self.assertTrue(any(
            "object mismatch" in reason
            for candidate in result.candidates
            for reason in candidate.reasons
        ))

    def test_multiple_facts_can_satisfy_one_query(self) -> None:
        result = self.evaluate(InformationNeed("DOG", "DOES"))

        self.assertGreaterEqual(len(result.satisfying), 3)
        self.assertEqual(
            {candidate.triple.obj for candidate in result.satisfying},
            {"HOUSE", "FOOD", "MEAT"},
        )

    def test_no_satisfying_fact_is_not_negation(self) -> None:
        result = self.evaluate(InformationNeed("DOG", "NEEDS", "WATER"))

        self.assertEqual(result.status, NO_SATISFYING_FACT)
        self.assertNotEqual(result.status, "FALSE")

    def test_retrieved_nonmatching_candidates_remain_explainable(self) -> None:
        result = self.evaluate(InformationNeed("DOG", "DOES", "WATER"))

        self.assertTrue(result.candidates)
        self.assertTrue(any(
            candidate.status == DOES_NOT_SATISFY
            for candidate in result.candidates
        ))
        rejected = next(candidate for candidate in result.candidates
                        if candidate.status == DOES_NOT_SATISFY)
        self.assertTrue(any("expected DOG" in reason or "expected WATER" in reason
                            for reason in rejected.reasons))

    def test_satisfaction_does_not_mutate_context_or_retrieval(self) -> None:
        before = len(self.context.facts)
        self.evaluate(InformationNeed("DOG", "DOES"))

        self.assertEqual(len(self.context.facts), before)


if __name__ == "__main__":
    unittest.main()
