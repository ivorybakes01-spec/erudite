from __future__ import annotations

import unittest

from eru.knowledge.core import triple_reasoner as public_reasoner
from eru.knowledge.core import triple_reasoner_models as models


class TripleReasonerModelBoundaryTests(unittest.TestCase):
    def test_inspection_and_learning_records_keep_legacy_imports(self) -> None:
        names = (
            "TripleInspection",
            "DerivationTrace",
            "ReasoningTrace",
            "SelfEvaluation",
            "ExplanationReport",
            "TripleConnection",
            "ConceptDiscovery",
            "PredicateDiscovery",
            "RelationshipDiscovery",
            "RelationshipHypothesis",
            "TraversalStep",
            "TraversalVisit",
            "CByte",
            "CBranch",
            "PotentialConflict",
            "ConflictSummary",
            "PolarityConflict",
            "EvidenceSummary",
            "KnowledgeExpansion",
            "LearningRevision",
            "PropositionDifference",
            "PropositionComparison",
            "ValidationIssue",
            "ValidationReport",
            "PredicateDefinition",
        )
        for name in names:
            with self.subTest(name=name):
                self.assertIs(getattr(public_reasoner, name), getattr(models, name))

    def test_reasoner_service_remains_in_legacy_module(self) -> None:
        self.assertEqual(
            public_reasoner.TripleReasoner.__module__,
            "eru.knowledge.core.triple_reasoner",
        )
        self.assertEqual(
            public_reasoner.ReasoningContext.__module__,
            "eru.knowledge.core.triple_reasoner",
        )


if __name__ == "__main__":
    unittest.main()
