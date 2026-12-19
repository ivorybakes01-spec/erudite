"""Adapt graph edges into explicitly mapped SemanticCore claims."""

from __future__ import annotations

from eru.knowledge.graph.graph import Edge
from eru.knowledge.core.semantic_core import (
    Argument,
    ClaimPremise,
    ClaimStatus,
    ConceptId,
    SemanticClaim,
)


class GraphConceptAdapter:
    """Convert graph edges using only caller-supplied symbol mappings.

    No normalization, concept creation, or symbol merging is performed.
    """

    def __init__(self, symbol_ids: dict[str, ConceptId]) -> None:
        self._symbol_ids = dict(symbol_ids)

    def adapt_edge(self, edge: Edge) -> SemanticClaim:
        subject = self._resolve(edge.subject)
        obj = self._resolve(edge.obj)
        if edge.inferred:
            if not edge.derivation or not edge.premises:
                raise ValueError("inferred graph edges require derivation and premises")
            premises = tuple(
                ClaimPremise(
                    subject=self._resolve(premise_subject),
                    relation=relation,
                    object=self._resolve(premise_object),
                )
                for premise_subject, relation, premise_object in edge.premises
            )
            return SemanticClaim(
                subject=subject,
                relation=edge.relation,
                object=obj,
                status=ClaimStatus.INFERRED,
                confidence=edge.confidence,
                source="legacy_graph_inference",
                premises=premises,
                derivation=edge.derivation,
                additional_arguments=self._additional_arguments(edge),
            )
        return SemanticClaim(
            subject=subject,
            relation=edge.relation,
            object=obj,
            status=ClaimStatus.DIRECT,
            confidence=edge.confidence,
            source="legacy_graph",
            evidence=tuple(edge.evidence),
            additional_arguments=self._additional_arguments(edge),
        )

    def _additional_arguments(self, edge: Edge) -> tuple[Argument, ...]:
        arguments: list[Argument] = []
        if edge.fourth_component is not None:
            arguments.append(
                Argument(
                    edge.fourth_role or "PREDICATE_DEPENDENT",
                    self._resolve(edge.fourth_component),
                )
            )
        if edge.modifier is not None:
            arguments.append(Argument("MODIFIER", self._resolve(edge.modifier)))
        return tuple(arguments)

    def _resolve(self, symbol: str) -> ConceptId:
        concept_id = self._symbol_ids.get(symbol)
        if concept_id is None:
            raise KeyError(f"no explicit concept ID mapping for graph symbol {symbol!r}")
        return concept_id
