"""Regression tests for retained public compatibility import paths."""

from __future__ import annotations

import unittest

from eru.adapters.graph_to_core import GraphConceptAdapter
from eru.adapters.semantic_core_adapter import (
    ConceptPromotion as CompatibilityConceptPromotion,
    GraphConceptAdapter as CompatibilityGraphConceptAdapter,
    SemanticCorePromoter as CompatibilitySemanticCorePromoter,
    SemanticPromotionResult as CompatibilitySemanticPromotionResult,
)
from eru.adapters.semantic_to_core import (
    ConceptPromotion,
    SemanticCorePromoter,
    SemanticPromotionResult,
)
from eru.knowledge.query_satisfaction import (
    DOES_NOT_SATISFY,
    NO_SATISFYING_FACT,
    SATISFIES,
    QuerySatisfaction,
    QuerySatisfactionLayer,
    SatisfactionResult,
)
from eru.runtime.query_satisfaction import (
    DOES_NOT_SATISFY as CompatibilityDoesNotSatisfy,
    NO_SATISFYING_FACT as CompatibilityNoSatisfyingFact,
    SATISFIES as CompatibilitySatisfies,
    QuerySatisfaction as CompatibilityQuerySatisfaction,
    QuerySatisfactionLayer as CompatibilityQuerySatisfactionLayer,
    SatisfactionResult as CompatibilitySatisfactionResult,
)


class CompatibilityImportTests(unittest.TestCase):
    def test_semantic_core_adapter_reexports_canonical_objects(self) -> None:
        self.assertIs(CompatibilityConceptPromotion, ConceptPromotion)
        self.assertIs(CompatibilityGraphConceptAdapter, GraphConceptAdapter)
        self.assertIs(CompatibilitySemanticCorePromoter, SemanticCorePromoter)
        self.assertIs(CompatibilitySemanticPromotionResult, SemanticPromotionResult)

    def test_runtime_query_satisfaction_reexports_canonical_objects(self) -> None:
        self.assertIs(CompatibilityDoesNotSatisfy, DOES_NOT_SATISFY)
        self.assertIs(CompatibilityNoSatisfyingFact, NO_SATISFYING_FACT)
        self.assertIs(CompatibilitySatisfies, SATISFIES)
        self.assertIs(CompatibilityQuerySatisfaction, QuerySatisfaction)
        self.assertIs(CompatibilityQuerySatisfactionLayer, QuerySatisfactionLayer)
        self.assertIs(CompatibilitySatisfactionResult, SatisfactionResult)


if __name__ == "__main__":
    unittest.main()
