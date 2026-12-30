"""Immutable inspection, traversal, and discovery records for TripleReasoner."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping

from eru.knowledge.core.semantic_core import (
    CBit,
    CBitComponent,
    CBitSize,
    Concept,
    ConceptId,
    DerivationId,
    Evidence,
    Event,
    EventId,
    KnowledgeStatus,
    PredicateApprovalScope,
    Polarity,
    PromotionPolicy,
    Proposition,
    PropositionAssessment,
    Quantification,
    PropositionId,
    ReferentId,
    Scope,
    StructuredData,
    Triple,
)


TripleValue = Concept | Event | Proposition | CBit | ConceptId | EventId | PropositionId
ResolvedReferent = Concept | Event | Proposition


@dataclass(frozen=True)
class TripleInspection:
    """A recursively expanded view; nested statement IDs remain explicit."""

    id: PropositionId
    subject: ResolvedReferent
    predicate: str
    object: Concept | Event | TripleInspection
    assessment: PropositionAssessment
    components: tuple[CBitComponent, ...] = ()


@dataclass(frozen=True)
class DerivationTrace:
    id: DerivationId
    rule: str
    confidence: float | None
    premises: tuple[ReasoningTrace, ...]


@dataclass(frozen=True)
class ReasoningTrace:
    proposition_id: PropositionId
    statement: TripleInspection
    evidence: tuple[Evidence, ...]
    derivations: tuple[DerivationTrace, ...]
    cycle: bool = False


@dataclass(frozen=True)
class SelfEvaluation:
    """Conservative audit of whether a conclusion is supported by its trace."""

    proposition_id: PropositionId
    assessment: PropositionAssessment
    follows: bool
    uncertainty: tuple[str, ...]
    assumptions: tuple[str, ...]


@dataclass(frozen=True)
class ExplanationReport:
    """A provenance-bearing explanation with explicit uncertainty."""

    proposition_id: PropositionId
    assessment: PropositionAssessment
    follows: bool
    steps: tuple[str, ...]
    uncertainty: tuple[str, ...]
    assumptions: tuple[str, ...]


@dataclass(frozen=True)
class TripleConnection:
    triple_id: PropositionId
    predicate: str
    matched_role: str
    other_referent: ReferentId
    assessment: PropositionAssessment
    other_role: str = "OBJECT"


@dataclass(frozen=True)
class ConceptDiscovery:
    """A provisional co-reference candidate based on shared observations."""

    referent: ReferentId
    candidate: ReferentId
    shared_predicates: tuple[str, ...]
    shared_endpoints: tuple[ReferentId, ...]


@dataclass(frozen=True)
class PredicateDiscovery:
    """A provisional predicate-definition candidate based on repeated usage."""

    predicate: str
    supporting_triples: tuple[PropositionId, ...]
    subjects: tuple[ReferentId, ...]
    objects: tuple[ReferentId, ...]
    examples: tuple[str, ...]


@dataclass(frozen=True)
class RelationshipDiscovery:
    """A structural candidate relationship found through a shared graph neighbor."""

    first: ReferentId
    second: ReferentId
    shared_via: ReferentId
    predicates: tuple[str, ...]


@dataclass(frozen=True)
class RelationshipHypothesis:
    """A non-established candidate proposed from a structural discovery."""

    discovery: RelationshipDiscovery
    candidate_predicate: str
    learning_record: KnowledgeExpansion


@dataclass(frozen=True)
class TraversalStep:
    triple_id: PropositionId
    predicate: str
    from_referent: ReferentId
    to_referent: ReferentId
    from_role: str
    to_role: str
    assessment: PropositionAssessment


@dataclass(frozen=True)
class TraversalVisit:
    referent_id: ReferentId
    depth: int
    path: tuple[TraversalStep, ...]


@dataclass(frozen=True)
class CByte:
    """An explicit, inspectable path made from canonical triple steps."""

    start: ReferentId
    end: ReferentId
    steps: tuple[TraversalStep, ...]

    @property
    def depth(self) -> int:
        return len(self.steps)


@dataclass(frozen=True)
class CBranch:
    """A bounded network view rooted at one referent."""

    root: ReferentId
    visits: tuple[TraversalVisit, ...]

    @property
    def depth(self) -> int:
        return max((visit.depth for visit in self.visits), default=0)


@dataclass(frozen=True)
class PotentialConflict:
    first_id: PropositionId
    first_predicate: str
    first_assessment: PropositionAssessment
    first_evidence: tuple[Evidence, ...]
    second_id: PropositionId
    second_predicate: str
    second_assessment: PropositionAssessment
    second_evidence: tuple[Evidence, ...]
    subject: ReferentId
    object: ReferentId
    first_context: str | None = None
    first_valid_from: str | None = None
    first_valid_until: str | None = None
    second_context: str | None = None
    second_valid_from: str | None = None
    second_valid_until: str | None = None


@dataclass(frozen=True)
class ConflictSummary:
    """A conservative evidence-state report for a conflict candidate.

    This does not resolve the underlying contradiction; it makes the current
    recorded support/challenge state explicit while preserving the structural
    candidate relationship that PHASES.txt requires.
    """

    candidate: PotentialConflict
    status: str
    supporting_evidence: int
    challenging_evidence: int
    uncertain: bool


@dataclass(frozen=True)
class PolarityConflict:
    """Same proposition frame recorded with explicit positive and negative polarity."""

    positive_id: PropositionId
    positive_assessment: PropositionAssessment
    positive_evidence: tuple[Evidence, ...]
    negative_id: PropositionId
    negative_assessment: PropositionAssessment
    negative_evidence: tuple[Evidence, ...]
    context: str | None


@dataclass(frozen=True)
class EvidenceSummary:
    proposition_id: PropositionId
    assessment: PropositionAssessment
    supporting: tuple[Evidence, ...]
    challenging: tuple[Evidence, ...]
    supporting_sources: tuple[str, ...]
    challenging_sources: tuple[str, ...]
    confidence_observations: tuple[float, ...]
    uncertainty_reasons: tuple[str, ...]

    @property
    def uncertain(self) -> bool:
        return bool(self.uncertainty_reasons)


@dataclass(frozen=True)
class KnowledgeExpansion:
    """A provisional learning record attached to a proposition.

    This is intentionally separate from truth assessment. A provisional record may
    represent an encountered pattern or candidate definition while the proposition
    itself remains structurally stored and epistemically unknown unless explicit
    evidence is later added.
    """

    proposition_id: PropositionId
    source: str
    confidence: float
    status: str = "PROVISIONAL"
    notes: str | None = None

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError("knowledge expansion source must not be empty")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("knowledge expansion confidence must be between 0 and 1")
        if not self.status.strip():
            raise ValueError("knowledge expansion status must not be empty")


@dataclass(frozen=True)
class LearningRevision:
    """A historical change to a provisional learning record."""

    proposition_id: PropositionId
    previous: KnowledgeExpansion
    current: KnowledgeExpansion
    reason: str

    def __post_init__(self) -> None:
        if not self.reason.strip():
            raise ValueError("learning revision reason must not be empty")


@dataclass(frozen=True)
class PropositionDifference:
    path: str
    first_value: object
    second_value: object


@dataclass(frozen=True)
class PropositionComparison:
    first_id: PropositionId
    second_id: PropositionId
    same_identity: bool
    same_structure: bool
    differences: tuple[PropositionDifference, ...]


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str


@dataclass(frozen=True)
class ValidationReport:
    valid: bool
    issues: tuple[ValidationIssue, ...]
    proposition_id: PropositionId | None = None


@dataclass(frozen=True)
class PredicateDefinition:
    """A provisional definition for a predicate that may be known or unknown."""

    name: str
    description: str | None = None
    confidence: float = 0.0
    status: str = "PROVISIONAL"
    examples: tuple[str, ...] = ()
    notes: str | None = None
    approval_scope: PredicateApprovalScope = PredicateApprovalScope.DEFINITION_ONLY
    fourth_component_role: str | None = None

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("predicate name must not be empty")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("predicate confidence must be between 0 and 1")
        if not self.status.strip():
            raise ValueError("predicate status must not be empty")
        if not isinstance(self.approval_scope, PredicateApprovalScope):
            raise TypeError("predicate approval scope must be a PredicateApprovalScope")
        if self.fourth_component_role is not None and (
            not self.fourth_component_role.strip()
            or self.fourth_component_role
            in {
                "SUBJECT",
                "OBJECT",
                "MODIFIER",
                "FREQUENCY",
                "PREVALENCE",
                "PREDICATE",
            }
        ):
            raise ValueError("fourth component role must be a non-reserved semantic role")
