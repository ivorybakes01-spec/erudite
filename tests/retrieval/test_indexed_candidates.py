"""Tests for dependent candidate retrieval through the structural index."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import InformationNeed
from eru.retrieval.indexed_candidates import IndexedCandidatePlanner
from eru.retrieval.knowledge_index import KnowledgeIndex
from eru.language.parser import Triple
from eru.retrieval.proof_retrieval import INHERITANCE_PATTERN, ProofPlanner


class IndexedCandidatePlannerTests(unittest.TestCase):
    def setUp(self) -> None:
        requirement = ProofPlanner().plan(
            InformationNeed("DOG", "CAN", "BREATHE")
        ).requirements
        self.requirement = next(
            item for item in requirement if item.pattern == INHERITANCE_PATTERN
        )
        self.planner = IndexedCandidatePlanner()

    def test_shared_variable_becomes_a_dependent_lookup(self) -> None:
        facts = [
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
            Triple("MAMMAL", "CAN", "BREATHE"),
            Triple("CAT", "IS_A", "ANIMAL"),
        ]

        result = self.planner.retrieve(self.requirement, KnowledgeIndex(facts))

        self.assertEqual(
            set(result.candidates),
            {
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("ANIMAL", "CAN", "BREATHE"),
            },
        )
        self.assertEqual(result.lookup_count, 2)

    def test_selective_unbound_premise_can_be_chosen_first(self) -> None:
        facts = [
            Triple("DOG", "IS_A", f"CLASS_{index}")
            for index in range(10)
        ]
        facts.append(Triple("CLASS_0", "CAN", "BREATHE"))

        result = self.planner.retrieve(
            self.requirement,
            KnowledgeIndex(facts),
        )

        self.assertEqual(result.premise_order, (1, 0))
        self.assertEqual(result.inspected_count, 2)

    def test_incomplete_join_returns_no_candidates(self) -> None:
        result = self.planner.retrieve(
            self.requirement,
            KnowledgeIndex([Triple("DOG", "IS_A", "ANIMAL")]),
        )

        self.assertEqual(result.candidates, ())

    def test_candidate_set_can_be_verified_by_evaluator(self) -> None:
        from eru.retrieval.proof_evaluator import ProofEvaluator

        result = self.planner.retrieve(
            self.requirement,
            KnowledgeIndex(
                [
                    Triple("DOG", "IS_A", "ANIMAL"),
                    Triple("ANIMAL", "CAN", "BREATHE"),
                    Triple("CAT", "CAN", "BREATHE"),
                ]
            ),
        )

        self.assertEqual(
            len(ProofEvaluator().evaluate(self.requirement, result.candidates)),
            1,
        )


if __name__ == "__main__":
    unittest.main()
