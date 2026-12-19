"""Measurement tests for proof-oriented retrieval beside current retrieval."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import InformationNeed, WorkingContext
from eru.retrieval.proof_retrieval import (
    DIRECT_PATTERN,
    IMPLICATION_PATTERN,
    INHERITANCE_PATTERN,
    KNOWN_PROOF_SPACE,
    ProofOrientedRetriever,
)


class ProofRetrievalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.context = WorkingContext()
        self.context.process(
            "A dog is an animal. It can bark. Animals can breathe. "
            "The dog will run. A cat can meow. The cat watched the dog. "
            "A wall is blue. A mouse can hide. The house has a kitchen. "
            "A bird can fly."
        )
        self.retriever = ProofOrientedRetriever()

    def test_direct_plan_retrieves_only_direct_shape(self) -> None:
        plan, candidates = self.retriever.retrieve(
            self.context, InformationNeed("DOG", "CAN", "BARK")
        )

        self.assertTrue(any(slot.pattern == DIRECT_PATTERN for slot in plan.slots))
        self.assertEqual(plan.coverage, KNOWN_PROOF_SPACE)
        self.assertEqual(
            [(candidate.triple.subject, candidate.triple.relation, candidate.triple.obj)
             for candidate in candidates],
            [("DOG", "CAN", "BARK")],
        )

    def test_implication_plan_retrieves_source_fact(self) -> None:
        _, candidates = self.retriever.retrieve(
            self.context, InformationNeed("DOG", "CAN", "RUN")
        )

        self.assertEqual(
            {(candidate.triple.subject, candidate.triple.relation, candidate.triple.obj)
             for candidate in candidates},
            {("DOG", "WILL", "RUN")},
        )
        self.assertIn(
            IMPLICATION_PATTERN,
            {slot.pattern for slot in candidates[0].slots},
        )

    def test_inheritance_plan_retrieves_both_premise_shapes(self) -> None:
        _, candidates = self.retriever.retrieve(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )

        triples = {
            (candidate.triple.subject, candidate.triple.relation, candidate.triple.obj)
            for candidate in candidates
        }
        self.assertEqual(
            triples,
            {
                ("DOG", "IS_A", "ANIMAL"),
                ("ANIMAL", "CAN", "BREATHE"),
            },
        )
        self.assertTrue(all(
            INHERITANCE_PATTERN in {slot.pattern for slot in candidate.slots}
            for candidate in candidates
        ))

    def test_unknown_query_has_no_planned_slots_or_candidates(self) -> None:
        plan, candidates = self.retriever.retrieve(
            self.context, InformationNeed("DOG", "NEEDS", "WATER")
        )

        self.assertTrue(plan.slots)
        self.assertEqual(candidates, [])

    def test_planner_does_not_traverse_unrelated_facts(self) -> None:
        _, candidates = self.retriever.retrieve(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )

        self.assertFalse(any(
            candidate.triple.subject == "CAT"
            or candidate.triple.subject == "WALL"
            for candidate in candidates
        ))

    def test_retrieval_is_non_mutating(self) -> None:
        before = list(self.context.facts)
        self.retriever.retrieve(
            self.context, InformationNeed("DOG", "CAN", "BREATHE")
        )

        self.assertEqual(self.context.facts, before)


if __name__ == "__main__":
    unittest.main()
