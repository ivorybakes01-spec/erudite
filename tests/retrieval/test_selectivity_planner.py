"""Standalone selectivity-aware premise-order experiments."""

from __future__ import annotations

import unittest

from eru.retrieval.indexed_candidates import IndexedCandidatePlanner
from eru.retrieval.knowledge_index import KnowledgeIndex
from eru.language.parser import Triple
from eru.retrieval.proof_evaluator import ProofEvaluator
from eru.retrieval.proof_retrieval import ProofRequirement, ProofVariable


class SelectivityPlannerTests(unittest.TestCase):
    requirement = ProofRequirement(
        "IS_A_INHERITANCE",
        (
            ("DOG", "IS_A", ProofVariable("X")),
            (ProofVariable("X"), "CAN", "BREATHE"),
        ),
        ("DOG", "CAN", "BREATHE"),
        "shared intermediate",
    )

    def retrieve(self, facts: list[Triple]):
        return IndexedCandidatePlanner().retrieve(
            self.requirement,
            KnowledgeIndex(facts),
        )

    def test_planner_chooses_rare_property_when_membership_branches(self) -> None:
        facts = [
            Triple("DOG", "IS_A", f"CLASS_{index}")
            for index in range(10_000)
        ]
        facts.append(Triple("CLASS_0", "CAN", "BREATHE"))

        result = self.retrieve(facts)

        self.assertEqual(result.premise_order, (1, 0))
        self.assertEqual(result.inspected_count, 2)
        self.assertEqual(len(result.candidates), 2)
        self.assertEqual(
            len(ProofEvaluator().evaluate(self.requirement, result.candidates)),
            1,
        )

    def test_planner_chooses_rare_membership_when_property_branches(self) -> None:
        facts = [Triple("DOG", "IS_A", "CLASS_0")]
        facts.extend(
            Triple(f"CLASS_{index}", "CAN", "BREATHE")
            for index in range(10_000)
        )

        result = self.retrieve(facts)

        self.assertEqual(result.premise_order, (0, 1))
        self.assertEqual(result.inspected_count, 2)
        self.assertEqual(len(result.candidates), 2)

    def test_planner_preserves_dependency_bindings_after_reordering(self) -> None:
        facts = [
            Triple("DOG", "IS_A", "MAMMAL"),
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("MAMMAL", "CAN", "WALK"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ]

        result = self.retrieve(facts)

        self.assertEqual(result.premise_order, (1, 0))
        self.assertEqual(
            set(result.candidates),
            {
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("ANIMAL", "CAN", "BREATHE"),
            },
        )

    def test_reordering_preserves_proofs_for_a_three_premise_chain(self) -> None:
        requirement = ProofRequirement(
            "CHAIN",
            (
                ("DOG", "IS_A", ProofVariable("X")),
                (ProofVariable("X"), "CAN", ProofVariable("Y")),
                (ProofVariable("Y"), "HAS_PROPERTY", ProofVariable("Z")),
            ),
            ("DOG", "HAS_PROPERTY", "LIGHT"),
            "three-premise dependency chain",
        )
        facts = [
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("DOG", "IS_A", "MAMMAL"),
            Triple("DOG", "IS_A", "BIRD"),
            Triple("DOG", "IS_A", "PET"),
            Triple("DOG", "IS_A", "CREATURE"),
            Triple("ANIMAL", "CAN", "FLY"),
            Triple("MAMMAL", "CAN", "WALK"),
            Triple("BIRD", "CAN", "SING"),
            Triple("PET", "CAN", "PLAY"),
            Triple("CREATURE", "CAN", "MOVE"),
            Triple("FLY", "HAS_PROPERTY", "LIGHT"),
        ]

        planned = IndexedCandidatePlanner().retrieve(
            requirement,
            KnowledgeIndex(facts),
        )
        planned_proofs = ProofEvaluator().evaluate(
            requirement,
            planned.candidates,
        )
        exhaustive_proofs = ProofEvaluator().evaluate(requirement, facts)

        self.assertEqual(planned.premise_order, (2, 1, 0))
        self.assertEqual(
            {proof.identity for proof in planned_proofs},
            {proof.identity for proof in exhaustive_proofs},
        )
        self.assertEqual(len(planned_proofs), 1)
        self.assertEqual(planned_proofs[0].binding.as_dict(), {
            "X": "ANIMAL",
            "Y": "FLY",
            "Z": "LIGHT",
        })


if __name__ == "__main__":
    unittest.main()
