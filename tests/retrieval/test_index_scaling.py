"""Candidate-reduction measurement for indexed proof requirements."""

from __future__ import annotations

import unittest

from eru.runtime.discourse import InformationNeed
from eru.retrieval.indexed_candidates import IndexedCandidatePlanner
from eru.retrieval.knowledge_index import KnowledgeIndex
from eru.language.parser import Triple
from eru.retrieval.proof_evaluator import ProofEvaluator
from eru.retrieval.proof_retrieval import INHERITANCE_PATTERN, ProofPlanner


class IndexedCandidateScalingTests(unittest.TestCase):
    def test_noisy_corpus_reduces_candidates_before_evaluation(self) -> None:
        facts = [
            Triple("DOG", "IS_A", "ANIMAL"),
            Triple("ANIMAL", "CAN", "BREATHE"),
            Triple("DOG", "NEEDS", "WATER"),
            Triple("DOG", "CAN", "RUN"),
        ]
        facts.extend(
            Triple(f"ENTITY_{i}", "CAN", "BREATHE")
            for i in range(5_000)
        )
        facts.extend(
            Triple(f"ENTITY_{i}", "IS_A", "ANIMAL")
            for i in range(5_000)
        )

        requirement = next(
            item
            for item in ProofPlanner().plan(
                InformationNeed("DOG", "CAN", "BREATHE")
            ).requirements
            if item.pattern == INHERITANCE_PATTERN
        )
        index = KnowledgeIndex(facts)
        result = IndexedCandidatePlanner().retrieve(requirement, index)
        proofs = ProofEvaluator().evaluate(requirement, result.candidates)

        self.assertEqual(len(facts), 10_004)
        self.assertEqual(len(result.candidates), 2)
        self.assertEqual(len(proofs), 1)
        self.assertLess(len(result.candidates), len(facts) / 1_000)


if __name__ == "__main__":
    unittest.main()
