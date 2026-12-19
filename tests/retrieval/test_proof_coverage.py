"""Measurements for proof-planner coverage and unsupported proof spaces."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import InformationNeed, WorkingContext
from eru.retrieval.proof_retrieval import (
    DIRECT_PATTERN,
    IMPLICATION_PATTERN,
    INHERITANCE_PATTERN,
    KNOWN_PROOF_SPACE,
    UNKNOWN_COVERAGE,
    ProofOrientedRetriever,
)


class ProofCoverageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.context = WorkingContext()
        self.context.process(
            "A bird is an animal. Animals need oxygen. "
            "A bird does something. A wall is blue."
        )
        self.retriever = ProofOrientedRetriever()

    def test_known_proof_with_evidence_reports_known_coverage(self) -> None:
        plan, candidates = self.retriever.retrieve(
            self.context, InformationNeed("BIRD", "NEEDS", "OXYGEN")
        )

        self.assertEqual(plan.coverage, KNOWN_PROOF_SPACE)
        self.assertTrue(candidates)
        self.assertEqual(
            {candidate.triple.relation for candidate in candidates},
            {"IS_A", "NEEDS"},
        )

    def test_known_proof_without_evidence_has_known_coverage_and_no_candidates(self) -> None:
        plan, candidates = self.retriever.retrieve(
            self.context, InformationNeed("BIRD", "NEEDS", "WATER")
        )

        self.assertEqual(plan.coverage, KNOWN_PROOF_SPACE)
        self.assertEqual(candidates, [])

    def test_unsupported_relation_does_not_expand_into_inference_slots(self) -> None:
        plan, candidates = self.retriever.retrieve(
            self.context, InformationNeed("BIRD", "DOES", "OXYGEN")
        )

        self.assertEqual(plan.coverage, KNOWN_PROOF_SPACE)
        self.assertEqual(
            {slot.pattern for slot in plan.slots},
            {DIRECT_PATTERN},
        )
        self.assertEqual(candidates, [])

    def test_related_looking_facts_are_not_proof_evidence_for_unsupported_relation(self) -> None:
        plan, candidates = self.retriever.retrieve(
            self.context, InformationNeed("BIRD", "DOES", "OXYGEN")
        )

        self.assertEqual(plan.coverage, KNOWN_PROOF_SPACE)
        self.assertFalse(any(
            candidate.triple.relation in {"IS_A", "NEEDS"}
            for candidate in candidates
        ))

    def test_multiple_known_mechanisms_are_exposed(self) -> None:
        plan, _ = self.retriever.retrieve(
            self.context, InformationNeed("BIRD", "CAN", "FLY")
        )

        self.assertEqual(plan.coverage, KNOWN_PROOF_SPACE)
        self.assertEqual(
            {slot.pattern for slot in plan.slots},
            {DIRECT_PATTERN, IMPLICATION_PATTERN, INHERITANCE_PATTERN},
        )

    def test_partial_query_has_unknown_coverage(self) -> None:
        plan, candidates = self.retriever.retrieve(
            self.context, InformationNeed(subject="BIRD", relation="CAN")
        )

        self.assertEqual(plan.coverage, UNKNOWN_COVERAGE)
        self.assertEqual(plan.slots, ())
        self.assertEqual(candidates, [])

    def test_coverage_retrieval_is_non_mutating(self) -> None:
        before = list(self.context.facts)
        self.retriever.retrieve(
            self.context, InformationNeed("BIRD", "NEEDS", "OXYGEN")
        )

        self.assertEqual(self.context.facts, before)


if __name__ == "__main__":
    unittest.main()
