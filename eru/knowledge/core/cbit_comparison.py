"""Structural comparison of canonical CBits without treating similarity as fact."""

from __future__ import annotations

from dataclasses import dataclass

from eru.knowledge.core.hypotheses import HypothesisRegistry, SemanticHypothesis
from eru.knowledge.core.semantic_core import CBit, Proposition, ReferentId
from eru.knowledge.core.triple_reasoner import TripleReasoner
from eru.semantics.semantic_comparison import (
    EquivalenceLevel,
    SimilarityLevel,
    StructuralComparison,
)


@dataclass(frozen=True)
class CBitComparison:
    structural: StructuralComparison
    semantic_similarity: SimilarityLevel
    equivalence: EquivalenceLevel
    matching_roles: tuple[str, ...]
    differing_roles: tuple[str, ...]
    predicate_symbols_match: bool
    evidence: tuple[str, ...]


def compare_cbits(left: CBit | Proposition, right: CBit | Proposition) -> CBitComparison:
    """Compare frame shape and exact representation; do not infer word meaning."""
    first = left.proposition if isinstance(left, CBit) else left
    second = right.proposition if isinstance(right, CBit) else right
    first_roles = {item.role for item in first.arguments}
    second_roles = {item.role for item in second.arguments}
    common = tuple(sorted(first_roles & second_roles))
    differing = tuple(sorted(first_roles ^ second_roles))
    same_predicate = first.predicate.casefold() == second.predicate.casefold()
    if not differing:
        structural = StructuralComparison.IDENTICAL
    elif common:
        structural = StructuralComparison.SIMILAR
    else:
        structural = StructuralComparison.DIFFERENT

    same_frame = (
        same_predicate
        and first.arguments == second.arguments
        and first.polarity == second.polarity
        and first.scope == second.scope
        and first.quantification == second.quantification
        and first.context == second.context
    )
    equivalence = EquivalenceLevel.ESTABLISHED if same_frame else EquivalenceLevel.UNKNOWN
    # Role overlap is structural evidence only. Without semantic alignment
    # evidence, report semantic similarity as unknown.
    similarity = SimilarityLevel.HIGH if same_frame else SimilarityLevel.UNKNOWN
    evidence = [f"shared argument roles: {', '.join(common) or 'none'}"]
    if same_predicate:
        evidence.append("predicate symbols match; contextual sense equivalence is not assumed")
    else:
        evidence.append("predicate symbols differ; semantic equivalence is unknown")
    if same_frame:
        evidence.append("canonical proposition structures are identical")
    return CBitComparison(
        structural, similarity, equivalence, common, differing, same_predicate,
        tuple(evidence),
    )


def propose_structural_analogies(
    reasoner: TripleReasoner,
    observed: CBit | Proposition,
    registry: HypothesisRegistry,
    *,
    context: str | None = None,
) -> tuple[SemanticHypothesis, ...]:
    """Create clearly tentative analogies to known predicate frames.

    Exact/repeated predicate identity is skipped. Candidate wording records
    structural resemblance only; it never says the unknown predicate means a
    familiar one.
    """
    proposition = observed.proposition if isinstance(observed, CBit) else observed
    if reasoner.predicate_definition(proposition.predicate) is not None:
        return ()
    observed_roles = {argument.role for argument in proposition.arguments}
    candidates = sorted(
        {
            fact.predicate
            for fact in reasoner.core.propositions()
            if fact.predicate.casefold() != proposition.predicate.casefold()
            and {argument.role for argument in fact.arguments} == observed_roles
            and reasoner.predicate_definition(fact.predicate) is not None
        },
        key=str.casefold,
    )
    return tuple(
        registry.propose(
            "PREDICATE_INTERPRETATION",
            proposition.predicate,
            f"may have a semantic frame structurally similar to {candidate}",
            context=context,
        )
        for candidate in candidates
    )
