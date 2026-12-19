"""Declarative proof-requirement measurements.

These tests validate shared-variable constraints only. They do not replace
the current retriever or introduce a new retrieval algorithm.
"""

from __future__ import annotations

import unittest

from eru.runtime.discourse import InformationNeed
from eru.language.parser import Triple
from eru.retrieval.proof_retrieval import (
    DIRECT_PATTERN,
    IMPLICATION_PATTERN,
    INHERITANCE_PATTERN,
    ProofPlanner,
    ProofVariable,
)


class ProofRequirementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.planner = ProofPlanner()

    def test_direct_requirement_describes_one_fact(self) -> None:
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BARK"))
        direct = next(
            requirement for requirement in plan.requirements
            if requirement.pattern == DIRECT_PATTERN
        )

        self.assertEqual(direct.premises, (("DOG", "CAN", "BARK"),))
        self.assertEqual(direct.conclusion, ("DOG", "CAN", "BARK"))

    def test_implication_requirement_preserves_source_and_conclusion(self) -> None:
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BARK"))
        implication = next(
            requirement for requirement in plan.requirements
            if requirement.pattern == IMPLICATION_PATTERN
        )

        self.assertEqual(implication.premises, (("DOG", "WILL", "BARK"),))
        self.assertEqual(implication.conclusion, ("DOG", "CAN", "BARK"))

    def test_inheritance_requirement_shares_one_intermediate_variable(self) -> None:
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BREATHE"))
        inheritance = next(
            requirement for requirement in plan.requirements
            if requirement.pattern == INHERITANCE_PATTERN
        )
        first, second = inheritance.premises

        self.assertIsInstance(first[2], ProofVariable)
        self.assertIsInstance(second[0], ProofVariable)
        self.assertEqual(first[2], second[0])

    def test_shared_variable_accepts_matching_intermediate(self) -> None:
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BREATHE"))
        inheritance = next(
            requirement for requirement in plan.requirements
            if requirement.pattern == INHERITANCE_PATTERN
        )

        bindings = inheritance.bindings_for([
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
        ])

        self.assertEqual(
            bindings,
            [(
                Triple("DOG", "IS_A", "ANIMAL"),
                Triple("ANIMAL", "CAN", "BREATHE"),
            )],
        )

    def test_shared_variable_rejects_mismatched_intermediates(self) -> None:
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BREATHE"))
        inheritance = next(
            requirement for requirement in plan.requirements
            if requirement.pattern == INHERITANCE_PATTERN
        )

        bindings = inheritance.bindings_for([
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("MAMMAL", "CAN", "BREATHE"),
        ])

        self.assertEqual(bindings, [])

    def test_multiple_valid_bindings_are_preserved(self) -> None:
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BREATHE"))
        inheritance = next(
            requirement for requirement in plan.requirements
            if requirement.pattern == INHERITANCE_PATTERN
        )

        bindings = inheritance.bindings_for([
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
            Triple("DOG", "IS_A", "MAMMAL"),
            Triple("MAMMAL", "CAN", "BREATHE"),
        ])

        self.assertEqual(len(bindings), 2)

    def test_requirement_explanation_is_inspectable(self) -> None:
        plan = self.planner.plan(InformationNeed("DOG", "CAN", "BREATHE"))
        inheritance = next(
            requirement for requirement in plan.requirements
            if requirement.pattern == INHERITANCE_PATTERN
        )
        explanation = inheritance.explain()

        self.assertIn("IS_A inheritance", explanation)
        self.assertIn("X", explanation)
        self.assertIn("Conclusion", explanation)

    def test_partial_query_has_no_requirements(self) -> None:
        plan = self.planner.plan(InformationNeed(subject="DOG", relation="CAN"))

        self.assertEqual(plan.requirements, ())


if __name__ == "__main__":
    unittest.main()
