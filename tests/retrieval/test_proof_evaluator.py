"""Tests for declarative proof evaluation over finite candidate facts."""

from __future__ import annotations

import unittest
from dataclasses import replace

from eru.runtime.discourse import InformationNeed
from eru.language.parser import Triple
from eru.retrieval.proof_evaluator import ProofEvaluator
from eru.retrieval.proof_retrieval import (
    DIRECT_PATTERN,
    IMPLICATION_PATTERN,
    INHERITANCE_PATTERN,
    ProofPlanner,
)


class ProofEvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.planner = ProofPlanner()
        self.evaluator = ProofEvaluator()

    def requirement(self):
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BREATHE"))
        return next(
            requirement for requirement in plan.requirements
            if requirement.pattern == INHERITANCE_PATTERN
        )

    def test_matching_two_premise_facts_produce_one_bound_proof(self) -> None:
        proofs = self.evaluator.evaluate(
            self.requirement(),
            [
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("ANIMAL", "CAN", "BREATHE"),
            ],
        )

        self.assertEqual(len(proofs), 1)
        self.assertEqual(proofs[0].binding.get("X"), "ANIMAL")
        self.assertEqual(
            proofs[0].premises,
            (
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("ANIMAL", "CAN", "BREATHE"),
            ),
        )

    def test_candidate_order_does_not_change_proof_identity(self) -> None:
        requirement = self.requirement()
        facts = [
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ]

        forward = self.evaluator.evaluate(requirement, facts)
        reversed_candidates = self.evaluator.evaluate(
            requirement, list(reversed(facts))
        )

        self.assertEqual(
            {proof.identity for proof in forward},
            {proof.identity for proof in reversed_candidates},
        )
        self.assertEqual(forward[0].premises, reversed_candidates[0].premises)

    def test_mismatched_variable_bindings_produce_no_proof(self) -> None:
        proofs = self.evaluator.evaluate(
            self.requirement(),
            [
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("MAMMAL", "CAN", "BREATHE"),
            ],
        )

        self.assertEqual(proofs, [])

    def test_irrelevant_candidate_facts_are_ignored(self) -> None:
        proofs = self.evaluator.evaluate(
            self.requirement(),
            [
                Triple("CAT", "IS_A", "ANIMAL"),
                Triple("ANIMAL", "CAN", "BREATHE"),
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("WALL", "HAS_PROPERTY", "BLUE"),
            ],
        )

        self.assertEqual(len(proofs), 1)
        self.assertEqual(proofs[0].binding.as_dict(), {"X": "ANIMAL"})

    def test_multiple_bindings_and_proofs_are_preserved(self) -> None:
        proofs = self.evaluator.evaluate(
            self.requirement(),
            [
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("ANIMAL", "CAN", "BREATHE"),
                Triple("DOG", "IS_A", "MAMMAL"),
                Triple("MAMMAL", "CAN", "BREATHE"),
            ],
        )

        self.assertEqual(
            {proof.binding.get("X") for proof in proofs},
            {"ANIMAL", "MAMMAL"},
        )
        self.assertEqual(len(proofs), 2)

    def test_cat_facts_do_not_join_with_dog_facts(self) -> None:
        proofs = self.evaluator.evaluate(
            self.requirement(),
            [
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("CAT", "CAN", "BREATHE"),
                Triple("ANIMAL", "CAN", "BREATHE"),
            ],
        )

        self.assertEqual(len(proofs), 1)
        self.assertEqual(proofs[0].binding.get("X"), "ANIMAL")

    def test_incomplete_premises_produce_no_proof(self) -> None:
        proofs = self.evaluator.evaluate(
            self.requirement(),
            [Triple("DOG", "IS_A", "ANIMAL")],
        )

        self.assertEqual(proofs, [])

    def test_duplicate_facts_do_not_duplicate_same_proof(self) -> None:
        fact = Triple("DOG", "CAN", "BREATHE")
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BREATHE"))
        direct = next(
            requirement for requirement in plan.requirements
            if requirement.pattern == DIRECT_PATTERN
        )

        proofs = self.evaluator.evaluate(direct, [fact, fact])

        self.assertEqual(len(proofs), 1)

    def test_direct_and_inheritance_proofs_remain_separate(self) -> None:
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BREATHE"))
        facts = [
            Triple("DOG", "CAN", "BREATHE"),
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ]

        proofs = self.evaluator.evaluate_all(plan.requirements, facts)

        self.assertEqual(
            {proof.requirement.pattern for proof in proofs},
            {DIRECT_PATTERN, INHERITANCE_PATTERN},
        )
        self.assertEqual(len(proofs), 2)

    def test_direct_implication_and_inheritance_paths_remain_distinct(self) -> None:
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BREATHE"))
        facts = [
            Triple("DOG", "CAN", "BREATHE"),
            Triple("DOG", "WILL", "BREATHE"),
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ]

        proofs = self.evaluator.evaluate_all(plan.requirements, facts)

        self.assertEqual(
            {proof.requirement.pattern for proof in proofs},
            {DIRECT_PATTERN, IMPLICATION_PATTERN, INHERITANCE_PATTERN},
        )
        self.assertEqual(len(proofs), 3)

    def test_semantically_duplicate_requirements_do_not_duplicate_proofs(self) -> None:
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BREATHE"))
        direct = next(
            requirement for requirement in plan.requirements
            if requirement.pattern == DIRECT_PATTERN
        )
        duplicate = replace(direct, description="same proof, different text")

        proofs = self.evaluator.evaluate_all(
            [direct, duplicate],
            [Triple("DOG", "CAN", "BREATHE")],
        )

        self.assertEqual(len(proofs), 1)
        self.assertEqual(proofs[0].identity[0], DIRECT_PATTERN)
        self.assertEqual(proofs[0].identity[3], proofs[0].binding)
        self.assertEqual(proofs[0].identity[4], (Triple("DOG", "CAN", "BREATHE"),))

    def test_explanation_preserves_binding_and_premises(self) -> None:
        proof = self.evaluator.evaluate(
            self.requirement(),
            [
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("ANIMAL", "CAN", "BREATHE"),
            ],
        )[0]
        explanation = proof.explain()

        self.assertIn("X=ANIMAL", explanation)
        self.assertIn("DOG --IS_A--> ANIMAL", explanation)
        self.assertIn("ANIMAL --CAN--> BREATHE", explanation)

    def test_evaluation_does_not_mutate_candidate_facts(self) -> None:
        facts = [
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ]
        before = list(facts)
        self.evaluator.evaluate(self.requirement(), facts)

        self.assertEqual(facts, before)


if __name__ == "__main__":
    unittest.main()
