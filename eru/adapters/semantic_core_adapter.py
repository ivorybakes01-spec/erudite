"""Compatibility exports for the SemanticCore adapter APIs."""

from eru.adapters.graph_to_core import GraphConceptAdapter
from eru.adapters.semantic_to_core import (
    ConceptPromotion,
    SemanticCorePromoter,
    SemanticPromotionResult,
)

__all__ = [
    "ConceptPromotion",
    "GraphConceptAdapter",
    "SemanticCorePromoter",
    "SemanticPromotionResult",
]
