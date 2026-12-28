"""ID-bearing triple access over the canonical SemanticCore registry."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Mapping

from eru.knowledge.core.semantic_core import (
    ApprovalAuthority,
    Argument,
    CBit,
    CBitComponent,
    CBitSize,
    Concept,
    ConceptId,
    DerivationId,
    Evidence,
    EvidenceOrigin,
    EvidenceStance,
    Event,
    EventId,
    KnowledgeStatus,
    PredicateApprovalScope,
    Polarity,
    PromotionPolicy,
    Proposition,
    PropositionAssessment,
    PropositionId,
    Quantification,
    ReferentId,
    SemanticCore,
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


class ReasoningContext:
    """Explicit validation/reasoning/output boundary around the canonical core.

    This is a lightweight architecture shell rather than a second semantic store.
    It composes the canonical reasoner and exposes the validation -> reasoning ->
    explanation workflow described in PHASES.txt without changing the underlying
    representation or truth semantics.
    """

    def __init__(self, reasoner: TripleReasoner | None = None) -> None:
        self.reasoner = reasoner or TripleReasoner()

    def validate_triple(
        self,
        subject: TripleValue,
        predicate: str,
        obj: TripleValue,
    ) -> ValidationReport:
        return self.reasoner.validate_triple(subject, predicate, obj)

    def validate_cbit(
        self,
        subject: TripleValue,
        predicate: str,
        obj: TripleValue,
        *,
        fourth_component: TripleValue | None = None,
        fourth_role: str | None = None,
        modifier: TripleValue | None = None,
        frequency: TripleValue | None = None,
        prevalence: TripleValue | None = None,
    ) -> ValidationReport:
        return self.reasoner.validate_cbit(
            subject,
            predicate,
            obj,
            fourth_component=fourth_component,
            fourth_role=fourth_role,
            modifier=modifier,
            frequency=frequency,
            prevalence=prevalence,
        )

    def accept_cbit(
        self,
        subject: TripleValue,
        predicate: str,
        obj: TripleValue,
        *,
        fourth_component: TripleValue | None = None,
        fourth_role: str | None = None,
        modifier: TripleValue | None = None,
        frequency: TripleValue | None = None,
        prevalence: TripleValue | None = None,
    ) -> CBit:
        return self.reasoner.create_cbit(
            subject,
            predicate,
            obj,
            fourth_component=fourth_component,
            fourth_role=fourth_role,
            modifier=modifier,
            frequency=frequency,
            prevalence=prevalence,
        )

    def accept_triple(
        self,
        subject: TripleValue,
        predicate: str,
        obj: TripleValue,
        *,
        source: str | None = None,
        confidence: float = 1.0,
        stance: EvidenceStance = EvidenceStance.SUPPORTS,
    ) -> Triple:
        """Validate, then store a supported triple in the canonical core."""
        report = self.validate_triple(subject, predicate, obj)
        if not report.valid:
            joined = "; ".join(f"{issue.code}: {issue.message}" for issue in report.issues)
            raise ValueError(f"triple validation failed: {joined}")
        triple = self.reasoner.create_triple(subject, predicate, obj)
        if source is not None:
            self.reasoner.add_evidence(
                triple.id,
                stance,
                source,
                confidence,
            )
        return triple

    def status_for(self, proposition_id: PropositionId):
        return self.reasoner.core.status_for(proposition_id)

    def set_status(
        self,
        proposition_id: PropositionId,
        status,
        *,
        actor: str,
        reason: str | None = None,
        authority: str | ApprovalAuthority | None = None,
        context: str | None = None,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ):
        return self.reasoner.core.set_status(
            proposition_id,
            status,
            actor=actor,
            reason=reason,
            authority=authority,
            context=context,
            valid_from=valid_from,
            valid_until=valid_until,
        )

    def approve(
        self,
        proposition_id: PropositionId,
        *,
        actor: str,
        approved: bool = True,
        status=None,
        reason: str | None = None,
        authority: str | ApprovalAuthority | None = None,
        context: str | None = None,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ):
        return self.reasoner.core.approve(
            proposition_id,
            actor=actor,
            approved=approved,
            status=status,
            reason=reason,
            authority=authority,
            context=context,
            valid_from=valid_from,
            valid_until=valid_until,
        )

    def mark_contradicted(
        self,
        proposition_id: PropositionId,
        *,
        actor: str,
        reason: str | None = None,
        authority: str | ApprovalAuthority | None = None,
        context: str | None = None,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ):
        return self.reasoner.core.mark_contradicted(
            proposition_id,
            actor=actor,
            reason=reason,
            authority=authority,
            context=context,
            valid_from=valid_from,
            valid_until=valid_until,
        )

    def set_promotion_policy(self, policy: PromotionPolicy) -> PromotionPolicy:
        return self.reasoner.core.set_promotion_policy(policy)

    def set_contradiction_policy(self, policy) -> object:
        return self.reasoner.core.set_contradiction_policy(policy)

    def contradiction_policy_summary(self) -> dict[str, object]:
        return self.reasoner.core.contradiction_policy_summary()

    def policy_summary(self) -> dict[str, object]:
        """Return the configured approval policy in a reviewable dictionary form."""
        return self.reasoner.core.policy_summary()

    def describe_promotion_policy(self) -> str:
        """Render the policy boundary in user-facing terms."""
        return self.reasoner.core.describe_promotion_policy()

    def can_promote(
        self,
        proposition_id: PropositionId,
        *,
        actor: str,
        reason: str | None = None,
        evidence_count: int = 0,
        confidence: float = 0.0,
        authority: str | ApprovalAuthority | None = None,
    ) -> tuple[bool, str | None]:
        return self.reasoner.core.can_promote(
            proposition_id,
            actor=actor,
            reason=reason,
            evidence_count=evidence_count,
            confidence=confidence,
            authority=authority,
        )

    def promote(
        self,
        proposition_id: PropositionId,
        *,
        actor: str,
        reason: str | None = None,
        status: KnowledgeStatus | None = None,
        evidence_count: int = 0,
        confidence: float = 0.0,
        authority: str | ApprovalAuthority | None = None,
    ):
        return self.reasoner.core.promote(
            proposition_id,
            actor=actor,
            reason=reason,
            status=status,
            evidence_count=evidence_count,
            confidence=confidence,
            authority=authority,
        )

    def propose_relationship_hypotheses(
        self,
        discoveries,
        *,
        candidate_predicate: str = "RELATED_TO",
        source: str = "relationship discovery",
        confidence: float = 0.5,
    ):
        return self.reasoner.propose_relationship_hypotheses(
            discoveries,
            candidate_predicate=candidate_predicate,
            source=source,
            confidence=confidence,
        )

    def record_hypothesis(
        self,
        subject: TripleValue,
        predicate: str,
        obj: TripleValue,
        *,
        source: str,
        confidence: float,
        notes: str | None = None,
    ) -> KnowledgeExpansion:
        return self.reasoner.record_hypothesis(
            subject,
            predicate,
            obj,
            source=source,
            confidence=confidence,
            notes=notes,
        )

    def revise_learning_record(self, proposition_id: PropositionId, **kwargs) -> LearningRevision:
        return self.reasoner.revise_learning_record(proposition_id, **kwargs)

    def learning_revisions(self, proposition_id: PropositionId) -> tuple[LearningRevision, ...]:
        return self.reasoner.learning_revisions(proposition_id)

    def explain(self, proposition_id: PropositionId) -> ReasoningTrace:
        return self.reasoner.explain(proposition_id)

    def discover_concepts(self, referent_id: ReferentId, *, supported_only: bool = False):
        return self.reasoner.discover_concepts(referent_id, supported_only=supported_only)

    def discover_predicates(self, *, minimum_support: int = 2, supported_only: bool = False):
        return self.reasoner.discover_predicates(
            minimum_support=minimum_support,
            supported_only=supported_only,
        )

    def propose_predicate_definitions(self, discoveries, *, source: str = "predicate discovery", confidence=None):
        return self.reasoner.propose_predicate_definitions(
            discoveries,
            source=source,
            confidence=confidence,
        )

    def discover_relationships(self, referent_id: ReferentId, *, supported_only: bool = False):
        return self.reasoner.discover_relationships(referent_id, supported_only=supported_only)

    def self_evaluate(self, proposition_id: PropositionId) -> SelfEvaluation:
        """Audit whether at least one complete, supported proof path exists.

        Derivations are alternatives: one invalid branch must not invalidate a
        separate complete proof. A provisional learning record remains an
        explicit assumption, and an empty-premise derivation is never accepted
        as a proof.
        """
        trace = self.explain(proposition_id)
        assessment = trace.statement.assessment
        learning_ids = {
            record.proposition_id for record in self._learning_records.values()
        }

        def audit(
            current: ReasoningTrace,
        ) -> tuple[bool, tuple[str, ...], tuple[str, ...]]:
            if current.cycle:
                return (
                    False,
                    (f"derivation cycle reaches {current.proposition_id}",),
                    (),
                )
            if current.proposition_id in learning_ids:
                return (
                    False,
                    (),
                    (f"provisional learning record {current.proposition_id}",),
                )

            current_assessment = current.statement.assessment
            if current_assessment is PropositionAssessment.SUPPORTED:
                # Direct supporting evidence is a complete base case. Other
                # derivations attached to this proposition are alternatives,
                # not conditions that must all be valid.
                return True, (), ()
            if current_assessment is PropositionAssessment.UNKNOWN:
                return (
                    False,
                    (
                        f"assessment is UNKNOWN: {current.proposition_id}",
                        f"no direct evidence or established proof supports {current.proposition_id}",
                    ),
                    (),
                )
            if current_assessment is PropositionAssessment.CHALLENGED:
                return (
                    False,
                    (f"assessment is CHALLENGED: {current.proposition_id}",),
                    (),
                )
            if current_assessment is PropositionAssessment.CONFLICTING:
                return (
                    False,
                    (f"evidence is conflicting: {current.proposition_id}",),
                    (),
                )

            if not current.derivations:
                return (
                    False,
                    (f"no derivation supports inferred proposition {current.proposition_id}",),
                    (),
                )

            failed_uncertainty: list[str] = []
            failed_assumptions: list[str] = []
            for derivation in current.derivations:
                branch_uncertainty: list[str] = []
                branch_assumptions: list[str] = []
                confidence_valid = True
                if not derivation.premises:
                    confidence_valid = False
                    branch_uncertainty.append(
                        f"derivation {derivation.id} has no premises"
                    )
                if derivation.confidence is None:
                    confidence_valid = False
                    branch_uncertainty.append(
                        f"derivation {derivation.id} has no confidence"
                    )
                elif derivation.confidence < 0.5:
                    confidence_valid = False
                    branch_uncertainty.append(
                        f"derivation {derivation.id} has low confidence"
                    )

                premises_valid = True
                for premise in derivation.premises:
                    valid, uncertainty, assumptions = audit(premise)
                    premises_valid = premises_valid and valid
                    branch_uncertainty.extend(uncertainty)
                    branch_assumptions.extend(assumptions)

                if confidence_valid and premises_valid:
                    # Existential proof semantics: any one complete derivation
                    # is enough, regardless of weaker alternative derivations.
                    return True, (), ()
                failed_uncertainty.extend(branch_uncertainty)
                failed_assumptions.extend(branch_assumptions)

            return (
                False,
                tuple(dict.fromkeys(failed_uncertainty)),
                tuple(dict.fromkeys(failed_assumptions)),
            )

        follows, uncertainty, assumptions = audit(trace)
        if assessment not in (
            PropositionAssessment.SUPPORTED,
            PropositionAssessment.INFERRED,
        ):
            follows = False
        return SelfEvaluation(
            proposition_id,
            assessment,
            follows,
            uncertainty,
            assumptions,
        )

    def explainability(self, proposition_id: PropositionId) -> ExplanationReport:
        return self.reasoner.explainability(proposition_id)

    def to_dict(self) -> dict[str, object]:
        return self.reasoner.to_dict()

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "ReasoningContext":
        return cls(TripleReasoner.from_dict(payload))

    def summarize(self, proposition_id: PropositionId) -> str:
        return self.reasoner.render_summary(proposition_id)

    def cbyte(
        self,
        start: ReferentId,
        end: ReferentId,
        *,
        max_depth: int = 2,
        supported_only: bool = False,
    ) -> CByte:
        return self.reasoner.cbyte(start, end, max_depth=max_depth, supported_only=supported_only)

    def cbranch(
        self,
        root: ReferentId,
        *,
        max_depth: int = 2,
        supported_only: bool = False,
    ) -> CBranch:
        return self.reasoner.cbranch(root, max_depth=max_depth, supported_only=supported_only)

    def relevant(
        self,
        start: ReferentId,
        *,
        predicate: str | None = None,
        max_depth: int = 2,
        supported_only: bool = False,
    ) -> tuple[Triple, ...]:
        return self.reasoner.relevant(
            start,
            predicate=predicate,
            max_depth=max_depth,
            supported_only=supported_only,
        )


class TripleReasoner:
    """Construct, inspect, and query triples without implicit inference.

    All statements are stored by SemanticCore. A triple can refer to another
    triple by passing its Proposition (or PropositionId) as the object.
    Creation stores structure only; evidence must be added explicitly.
    """

    def __init__(self, core: SemanticCore | None = None) -> None:
        self.core = core or SemanticCore()
        self._concept_ids_by_label: dict[str, ConceptId] = {
            concept.label.strip().casefold(): concept.id
            for concept in self.core.concepts()
            if concept.label is not None
        }
        self._learning_records: dict[PropositionId, KnowledgeExpansion] = {}
        self._learning_revisions: dict[PropositionId, list[LearningRevision]] = {}
        self._predicate_definitions: dict[str, PredicateDefinition] = {}

    def to_dict(self) -> dict[str, object]:
        """Serialize canonical state plus provisional learning state."""
        def expansion(record: KnowledgeExpansion) -> dict[str, object]:
            return {
                "proposition_id": str(record.proposition_id),
                "source": record.source,
                "confidence": record.confidence,
                "status": record.status,
                "notes": record.notes,
            }

        return {
            "format": "eru.triple-reasoner",
            "version": 1,
            "core": self.core.to_dict(),
            "learning_records": [expansion(record) for record in self.learning_records()],
            "learning_revisions": [
                {
                    "proposition_id": str(revision.proposition_id),
                    "previous": expansion(revision.previous),
                    "current": expansion(revision.current),
                    "reason": revision.reason,
                }
                for revisions in self._learning_revisions.values()
                for revision in revisions
            ],
            "predicate_definitions": [
                {
                    "name": definition.name,
                    "description": definition.description,
                    "confidence": definition.confidence,
                    "status": definition.status,
                    "examples": list(definition.examples),
                    "notes": definition.notes,
                    "approval_scope": definition.approval_scope.value,
                    "fourth_component_role": definition.fourth_component_role,
                }
                for definition in self._predicate_definitions.values()
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "TripleReasoner":
        """Restore canonical state and preserve all provisional learning history."""
        if not isinstance(payload, dict) or payload.get("format") != "eru.triple-reasoner":
            raise ValueError("unsupported TripleReasoner snapshot format")
        if payload.get("version") != 1:
            raise ValueError("unsupported TripleReasoner snapshot version")
        core_payload = payload.get("core")
        if not isinstance(core_payload, dict):
            raise TypeError("snapshot core must be an object")
        reasoner = cls(SemanticCore.from_dict(core_payload))

        def require_list(key: str) -> list[object]:
            value = payload.get(key, [])
            if not isinstance(value, list):
                raise TypeError(f"snapshot {key} must be a list")
            return value

        def restore_expansion(raw: object, require_id: bool = False) -> KnowledgeExpansion:
            if not isinstance(raw, dict):
                raise TypeError("snapshot learning record must be an object")
            proposition_raw = raw.get("proposition_id")
            if require_id and not isinstance(proposition_raw, str):
                raise TypeError("snapshot learning record proposition_id must be a string")
            if not isinstance(proposition_raw, str) if not require_id else False:
                raise TypeError("snapshot learning record proposition_id must be a string")
            source = raw.get("source")
            confidence = raw.get("confidence")
            status = raw.get("status")
            notes = raw.get("notes")
            if not isinstance(source, str) or not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
                raise TypeError("snapshot learning record source and confidence are invalid")
            if not isinstance(status, str):
                raise TypeError("snapshot learning record status must be a string")
            if notes is not None and not isinstance(notes, str):
                raise TypeError("snapshot learning record notes must be a string or null")
            restoration_id = PropositionId(proposition_raw) if proposition_raw is not None else PropositionId("")
            if restoration_id not in {proposition.id for proposition in reasoner.core.propositions()}:
                raise ValueError(f"snapshot learning record refers to unknown proposition: {restoration_id}")
            return KnowledgeExpansion(
                restoration_id,
                source,
                float(confidence),
                status=status,
                notes=notes,
            )

        restored_records: dict[PropositionId, KnowledgeExpansion] = {}
        for raw in require_list("learning_records"):
            record = restore_expansion(raw, require_id=True)
            restored_records[record.proposition_id] = record
        reasoner._learning_records = restored_records

        for raw in require_list("learning_revisions"):
            if not isinstance(raw, dict):
                raise TypeError("snapshot learning revision must be an object")
            proposition_raw = raw.get("proposition_id")
            if not isinstance(proposition_raw, str):
                raise TypeError("snapshot learning revision proposition_id must be a string")
            previous = restore_expansion(raw.get("previous"))
            current = restore_expansion(raw.get("current"))
            reason = raw.get("reason")
            if not isinstance(reason, str):
                raise TypeError("snapshot learning revision reason must be a string")
            proposition_id = PropositionId(proposition_raw)
            if previous.proposition_id != proposition_id:
                raise ValueError("snapshot learning revision previous record has a different proposition_id")
            if current.proposition_id != proposition_id:
                raise ValueError("snapshot learning revision current record has a different proposition_id")
            if proposition_id not in restored_records:
                raise ValueError("snapshot learning revision has no matching current learning record")
            reasoner._learning_revisions.setdefault(proposition_id, []).append(
                LearningRevision(proposition_id, previous, current, reason)
            )

        for raw in require_list("predicate_definitions"):
            if not isinstance(raw, dict):
                raise TypeError("snapshot predicate definition must be an object")
            name = raw.get("name")
            description = raw.get("description")
            confidence = raw.get("confidence")
            status = raw.get("status")
            examples = raw.get("examples")
            notes = raw.get("notes")
            approval_scope = raw.get("approval_scope")
            fourth_component_role = raw.get("fourth_component_role")
            if not isinstance(name, str) or not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
                raise TypeError("snapshot predicate definition fields are invalid")
            if not isinstance(status, str) or not isinstance(examples, list) or not all(isinstance(item, str) for item in examples):
                raise TypeError("snapshot predicate definition fields are invalid")
            if description is not None and not isinstance(description, str):
                raise TypeError("snapshot predicate description must be a string or null")
            if notes is not None and not isinstance(notes, str):
                raise TypeError("snapshot predicate notes must be a string or null")
            if fourth_component_role is not None and not isinstance(
                fourth_component_role, str
            ):
                raise TypeError(
                    "snapshot fourth_component_role must be a string or null"
                )
            if not isinstance(approval_scope, str):
                raise TypeError("snapshot predicate approval_scope must be a string")
            definition = PredicateDefinition(
                name,
                description=description,
                confidence=float(confidence),
                status=status,
                examples=tuple(examples),
                notes=notes,
                approval_scope=PredicateApprovalScope(approval_scope),
                fourth_component_role=fourth_component_role,
            )
            reasoner._predicate_definitions[name.casefold()] = definition
        return reasoner

    def entity(self, label: str) -> Concept:
        """Return a shared concept for a label within this reasoner."""
        normalized = label.strip()
        if not normalized:
            raise ValueError("entity label must not be empty")
        key = normalized.casefold()
        existing_id = self._concept_ids_by_label.get(key)
        if existing_id is not None:
            existing = self.core.get_concept(existing_id)
            if existing is None:
                raise RuntimeError(f"entity registry references missing concept: {existing_id}")
            return existing
        concept = self.core.create_concept(label=normalized)
        self._concept_ids_by_label[key] = concept.id
        return concept

    def create_triple(
        self,
        subject: TripleValue,
        predicate: str,
        obj: TripleValue,
        *,
        context: str | None = None,
    ) -> Triple:
        """Create a triple from referent objects/IDs, without asserting it."""
        return self.core.create_triple(
            self._referent_id(subject),
            predicate,
            self._referent_id(obj),
            context=context,
        )

    def create_cbit(
        self,
        subject: TripleValue,
        predicate: str,
        obj: TripleValue,
        *,
        fourth_component: TripleValue | None = None,
        fourth_role: str | None = None,
        modifier: TripleValue | None = None,
        frequency: TripleValue | None = None,
        prevalence: TripleValue | None = None,
        context: str | None = None,
        data: StructuredData | None = None,
    ) -> CBit:
        """Create one complete CBit, preserving all roles in one proposition."""
        definition = self.predicate_definition(predicate)
        resolved_role = fourth_role
        if fourth_component is not None and resolved_role is None and definition is not None:
            resolved_role = definition.fourth_component_role
        report = self.validate_cbit(
            subject,
            predicate,
            obj,
            fourth_component=fourth_component,
            fourth_role=resolved_role,
            modifier=modifier,
            frequency=frequency,
            prevalence=prevalence,
        )
        if not report.valid:
            joined = "; ".join(
                f"{issue.code}: {issue.message}" for issue in report.issues
            )
            raise ValueError(f"CBit validation failed: {joined}")
        return self.core.create_cbit(
            self._referent_id(subject),
            predicate,
            self._referent_id(obj),
            fourth_component=(
                None
                if fourth_component is None
                else self._referent_id(fourth_component)
            ),
            fourth_role=resolved_role,
            modifier=None if modifier is None else self._referent_id(modifier),
            frequency=None if frequency is None else self._referent_id(frequency),
            prevalence=None if prevalence is None else self._referent_id(prevalence),
            context=context,
            data=data,
        )

    def validate_cbit(
        self,
        subject: TripleValue,
        predicate: str,
        obj: TripleValue,
        *,
        fourth_component: TripleValue | None = None,
        fourth_role: str | None = None,
        modifier: TripleValue | None = None,
        frequency: TripleValue | None = None,
        prevalence: TripleValue | None = None,
    ) -> ValidationReport:
        """Check the exact CBit shape and all referenced IDs without storing it."""
        issues: list[ValidationIssue] = []
        if not isinstance(predicate, str) or not predicate.strip():
            issues.append(
                ValidationIssue("predicate-empty", "predicate must be a non-empty string")
            )
        if fourth_component is None and fourth_role is not None:
            issues.append(
                ValidationIssue(
                    "fourth-role-without-component",
                    "fourth_role requires a fourth_component",
                )
            )

        values = [("subject", subject), ("object", obj)]
        if fourth_component is not None:
            values.append(("fourth component", fourth_component))
        if modifier is not None:
            values.append(("modifier", modifier))
        if frequency is not None:
            values.append(("frequency", frequency))
        if prevalence is not None:
            values.append(("prevalence", prevalence))
        for label, value in values:
            try:
                self.core.resolve_referent(self._referent_id(value))
            except KeyError:
                issues.append(
                    ValidationIssue(
                        f"{label.replace(' ', '-')}-unknown",
                        f"{label} refers to an unknown referent",
                    )
                )

        if not issues:
            arguments = [Argument("SUBJECT", self._referent_id(subject))]
            arguments.append(Argument("OBJECT", self._referent_id(obj)))
            if fourth_component is not None:
                arguments.append(
                    Argument(
                        fourth_role or "PREDICATE_DEPENDENT",
                        self._referent_id(fourth_component),
                    )
                )
            if modifier is not None:
                arguments.append(Argument("MODIFIER", self._referent_id(modifier)))
            if frequency is not None:
                arguments.append(Argument("FREQUENCY", self._referent_id(frequency)))
            if prevalence is not None:
                arguments.append(Argument("PREVALENCE", self._referent_id(prevalence)))
            try:
                CBit(
                    Proposition(
                        PropositionId("validation"),
                        predicate,
                        tuple(arguments),
                        Polarity.POSITIVE,
                        Scope.INDIVIDUAL,
                        Quantification.NONE,
                    )
                )
            except ValueError as error:
                issues.append(ValidationIssue("cbit-shape", str(error)))
        return ValidationReport(not issues, tuple(issues))

    def query_cbits(
        self,
        *,
        predicate: str | None = None,
        component: ReferentId | None = None,
        role: str | None = None,
        size: CBitSize | None = None,
        supported_only: bool = False,
    ) -> tuple[CBit, ...]:
        """Find whole CBits by predicate, component reference, role, or size."""
        matches = []
        for cbit in self.core.cbits():
            if predicate is not None and cbit.predicate != predicate:
                continue
            if component is not None and not any(
                argument.referent == component
                for argument in cbit.proposition.arguments
            ):
                continue
            if role is not None and not any(
                argument.role == role
                and (component is None or argument.referent == component)
                for argument in cbit.proposition.arguments
            ):
                continue
            if size is not None and cbit.size is not CBitSize(size):
                continue
            if supported_only and self.core.assessment_for(cbit.id) not in (
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            ):
                continue
            matches.append(cbit)
        return tuple(matches)

    def set_status(
        self,
        proposition_id: PropositionId,
        status: KnowledgeStatus,
        *,
        actor: str,
        reason: str | None = None,
        authority: str | ApprovalAuthority | None = None,
        context: str | None = None,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ):
        return self.core.set_status(
            proposition_id,
            status,
            actor=actor,
            reason=reason,
            authority=authority,
            context=context,
            valid_from=valid_from,
            valid_until=valid_until,
        )

    def mark_contradicted(
        self,
        proposition_id: PropositionId,
        *,
        actor: str,
        reason: str | None = None,
        authority: str | ApprovalAuthority | None = None,
        context: str | None = None,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ):
        return self.core.mark_contradicted(
            proposition_id,
            actor=actor,
            reason=reason,
            authority=authority,
            context=context,
            valid_from=valid_from,
            valid_until=valid_until,
        )

    def set_promotion_policy(self, policy: PromotionPolicy) -> PromotionPolicy:
        return self.core.set_promotion_policy(policy)

    def set_contradiction_policy(self, policy) -> object:
        return self.core.set_contradiction_policy(policy)

    def contradiction_policy_summary(self) -> dict[str, object]:
        return self.core.contradiction_policy_summary()

    def policy_summary(self) -> dict[str, object]:
        """Return the configured approval policy in a reviewable dictionary form."""
        return self.core.policy_summary()

    def describe_promotion_policy(self) -> str:
        """Render the configured promotion policy in plain language."""
        return self.core.describe_promotion_policy()

    def can_promote(
        self,
        proposition_id: PropositionId,
        *,
        actor: str,
        reason: str | None = None,
        evidence_count: int = 0,
        confidence: float = 0.0,
        authority: str | ApprovalAuthority | None = None,
    ) -> tuple[bool, str | None]:
        return self.core.can_promote(
            proposition_id,
            actor=actor,
            reason=reason,
            evidence_count=evidence_count,
            confidence=confidence,
            authority=authority,
        )

    def promote(
        self,
        proposition_id: PropositionId,
        *,
        actor: str,
        reason: str | None = None,
        status: KnowledgeStatus | None = None,
        evidence_count: int = 0,
        confidence: float = 0.0,
        authority: str | ApprovalAuthority | None = None,
        context: str | None = None,
        valid_from: str | None = None,
        valid_until: str | None = None,
    ):
        return self.core.promote(
            proposition_id,
            actor=actor,
            reason=reason,
            status=status,
            evidence_count=evidence_count,
            confidence=confidence,
            authority=authority,
            context=context,
            valid_from=valid_from,
            valid_until=valid_until,
        )

    def get_triple(self, triple_id: PropositionId) -> Triple | None:
        return self.core.get_triple(triple_id)

    def record_hypothesis(
        self,
        subject: TripleValue,
        predicate: str,
        obj: TripleValue,
        *,
        source: str,
        confidence: float,
        notes: str | None = None,
    ) -> KnowledgeExpansion:
        """Record a provisional learning candidate without asserting it true.

        The proposition is created and its ID is retained, but the record remains
        separate from the core assessment trail. This models the "learn without
        automatically establishing truth" requirement from PHASES.txt.
        """
        if not predicate.strip():
            raise ValueError("predicate must not be empty")
        if not source.strip():
            raise ValueError("source must not be empty")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")

        triple = self.create_triple(subject, predicate, obj)
        record = KnowledgeExpansion(
            triple.id,
            source,
            confidence,
            notes=notes,
        )
        self._learning_records[triple.id] = record
        return record

    def learning_records(self) -> tuple[KnowledgeExpansion, ...]:
        """Return recorded provisional expansions in insertion order."""
        return tuple(self._learning_records.values())

    def revise_learning_record(
        self,
        proposition_id: PropositionId,
        *,
        source: str | None = None,
        confidence: float | None = None,
        status: str | None = None,
        notes: str | None = None,
        reason: str,
    ) -> LearningRevision:
        """Replace a learning record while preserving the complete prior record."""
        previous = self._learning_records.get(proposition_id)
        if previous is None:
            raise KeyError(f"unknown learning record: {proposition_id}")
        if not reason.strip():
            raise ValueError("learning revision reason must not be empty")
        current_source = previous.source if source is None else source
        current_confidence = previous.confidence if confidence is None else confidence
        current_notes = previous.notes if notes is None else notes
        current_status = previous.status if status is None else status
        current = KnowledgeExpansion(
            proposition_id,
            current_source,
            current_confidence,
            status=current_status,
            notes=current_notes,
        )
        revision = LearningRevision(proposition_id, previous, current, reason)
        self._learning_revisions.setdefault(proposition_id, []).append(revision)
        self._learning_records[proposition_id] = current
        return revision

    def learning_revisions(self, proposition_id: PropositionId) -> tuple[LearningRevision, ...]:
        if proposition_id not in self._learning_records:
            raise KeyError(f"unknown learning record: {proposition_id}")
        return tuple(self._learning_revisions.get(proposition_id, ()))

    def register_predicate_definition(
        self,
        name: str,
        *,
        description: str | None = None,
        confidence: float = 0.0,
        status: str = "PROVISIONAL",
        examples: tuple[str, ...] | list[str] | None = None,
        notes: str | None = None,
        approval_scope: str | PredicateApprovalScope = PredicateApprovalScope.DEFINITION_ONLY,
        fourth_component_role: str | None = None,
    ) -> PredicateDefinition:
        """Record a provisional or known predicate definition.

        This preserves the distinction between a predicate's surface form and the
        evidence supporting its semantics; it never upgrades a term into truth by
        itself. The approval scope remains explicit so a definition can be approved
        without silently authorizing every proposition containing that predicate.
        """
        if not name.strip():
            raise ValueError("predicate name must not be empty")
        if not status.strip():
            raise ValueError("predicate status must not be empty")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("predicate confidence must be between 0 and 1")

        normalized_scope = (
            PredicateApprovalScope(approval_scope)
            if isinstance(approval_scope, str)
            else approval_scope
        )
        if not isinstance(normalized_scope, PredicateApprovalScope):
            raise TypeError("predicate approval scope must be a PredicateApprovalScope or string value")

        definition = PredicateDefinition(
            name.strip(),
            description=description.strip() if description is not None else None,
            confidence=confidence,
            status=status,
            examples=tuple(examples) if examples is not None else (),
            notes=notes,
            approval_scope=normalized_scope,
            fourth_component_role=fourth_component_role,
        )
        self._predicate_definitions[name.casefold()] = definition
        return definition

    def learn_predicate(
        self,
        name: str,
        *,
        examples: tuple[str, ...] | list[str] | None = None,
        source: str = "observed usage",
        confidence: float | None = None,
        description: str | None = None,
        notes: str | None = None,
        approval_scope: str | PredicateApprovalScope = PredicateApprovalScope.DEFINITION_ONLY,
        fourth_component_role: str | None = None,
    ) -> PredicateDefinition:
        """Turn observed predicate usage into a provisional definition.

        This is explicitly a learning record, not a promotion to truth. It stores a
        candidate definition and observed examples while leaving every proposition's
        epistemic status unchanged unless evidence is added separately. The default
        approval scope keeps the definition separate from proposition-level truth.
        """
        if not name.strip():
            raise ValueError("predicate name must not be empty")
        if not source.strip():
            raise ValueError("predicate learning source must not be empty")

        normalized_scope = (
            PredicateApprovalScope(approval_scope)
            if isinstance(approval_scope, str)
            else approval_scope
        )
        if not isinstance(normalized_scope, PredicateApprovalScope):
            raise TypeError("predicate approval scope must be a PredicateApprovalScope or string value")

        if examples is None:
            observed = tuple(
                self._example_text_for(triple)
                for triple in self.triples()
                if triple.predicate.casefold() == name.strip().casefold()
            )
        else:
            observed = tuple(str(example) for example in examples)

        if confidence is None:
            confidence_value = 0.5 if observed else 0.0
        else:
            confidence_value = confidence

        return self.register_predicate_definition(
            name,
            description=description,
            confidence=confidence_value,
            status="PROVISIONAL",
            examples=observed,
            notes=(notes or f"Learned from {source}"),
            approval_scope=normalized_scope,
            fourth_component_role=fourth_component_role,
        )

    def predicate_definition(self, name: str) -> PredicateDefinition | None:
        """Return a known predicate definition, if any."""
        return self._predicate_definitions.get(name.strip().casefold())

    def describe_predicate_approval_policy(self, name: str) -> str:
        """Render a conservative approval summary for a predicate definition.

        By default, a predicate definition may be approved without approving the
        propositions that use it. The proposition-level promotion policy remains
        authoritative for any specific claim.
        """
        definition = self.predicate_definition(name)
        if definition is None:
            return f"Predicate {name!r} has no documented approval scope."
        if definition.approval_scope == PredicateApprovalScope.DEFINITION_ONLY:
            return (
                f"Predicate {definition.name!r} is approved only at the definition layer. "
                "This does not automatically establish any proposition using the predicate; "
                "each proposition still requires its own evidence, confidence, and approval."
            )
        if definition.approval_scope == PredicateApprovalScope.DEPENDENT_PROPOSITIONS:
            return (
                f"Predicate {definition.name!r} carries a dependent-proposition approval scope. "
                "The definition may justify associated claims only when those claims are explicitly "
                "reviewed under the active promotion policy."
            )
        return (
            f"Predicate {definition.name!r} requires explicit proposition-level approval for each claim. "
            "This is the strictest policy and prevents a predicate approval from silently promoting unrelated usages."
        )

    def predicate_policy_summary(self, name: str) -> dict[str, object]:
        """Return the reviewable scope semantics for one predicate definition."""
        definition = self.predicate_definition(name)
        if definition is None:
            return {
                "predicate": name,
                "known": False,
                "scope": None,
                "requires_explicit_proposition_review": True,
                "summary": f"Predicate {name!r} has no documented approval scope.",
            }
        scope = definition.approval_scope.review_summary()
        scope.update(
            {
                "predicate": definition.name,
                "known": True,
                "status": definition.status,
                "confidence": definition.confidence,
                "description": definition.description,
                "examples": list(definition.examples),
                "summary": self.describe_predicate_approval_policy(name),
            }
        )
        return scope

    def known_predicates(self) -> tuple[PredicateDefinition, ...]:
        """Return the registry of predicate definitions in insertion order."""
        return tuple(self._predicate_definitions.values())

    def triples(self) -> tuple[Triple, ...]:
        """Return stored triple-shaped propositions, including embedded ones."""
        return tuple(
            proposition
            for proposition in self.core.triples()
            if proposition.subject is not None and proposition.object is not None
        )

    def query(
        self,
        *,
        subject: ReferentId | None = None,
        predicate: str | None = None,
        obj: ReferentId | None = None,
        supported_only: bool = False,
    ) -> tuple[Triple, ...]:
        """Find exact triple matches; optionally require support or derivation.

        Nested propositions are queryable because they are stored as referenced
        objects. Their presence alone does not satisfy ``supported_only``.
        """
        matches = tuple(
            triple
            for triple in self.triples()
            if (subject is None or triple.subject == subject)
            and (predicate is None or triple.predicate == predicate)
            and (obj is None or triple.object == obj)
        )
        if not supported_only:
            return matches
        return tuple(
            triple
            for triple in matches
            if self.core.assessment_for(triple.id)
            in (PropositionAssessment.SUPPORTED, PropositionAssessment.INFERRED)
        )

    def validate_triple(
        self,
        subject: TripleValue,
        predicate: str,
        obj: TripleValue,
    ) -> ValidationReport:
        """Validate a candidate triple before it enters the knowledge store.

        This is a structural guardrail: it checks referents, predicate shape, and
        nested proposition identity without claiming semantic correctness.
        """
        issues: list[ValidationIssue] = []
        if not isinstance(predicate, str):
            issues.append(ValidationIssue("predicate-type", "predicate must be a string"))
        elif not predicate.strip():
            issues.append(ValidationIssue("predicate-empty", "predicate must not be empty"))

        for label, value in (("subject", subject), ("object", obj)):
            if value is None:
                issues.append(ValidationIssue(f"{label}-missing", f"{label} must be provided"))
                continue
            referent_id = self._referent_id(value)
            try:
                self.core.resolve_referent(referent_id)
            except KeyError:
                issues.append(
                    ValidationIssue(
                        f"{label}-unknown",
                        f"{label} refers to an unknown referent ID: {referent_id!r}",
                    )
                )

        return ValidationReport(not issues, tuple(issues))

    def validate_proposition(self, proposition_id: PropositionId) -> ValidationReport:
        """Validate an existing proposition's structure and referents."""
        issues: list[ValidationIssue] = []
        proposition = self.core.get_proposition(proposition_id)
        if proposition is None:
            return ValidationReport(False, (ValidationIssue("unknown-proposition", f"unknown proposition ID: {proposition_id!r}"),), proposition_id)

        if not proposition.predicate.strip():
            issues.append(ValidationIssue("predicate-empty", "predicate must not be empty"))

        for argument in proposition.arguments:
            try:
                self.core.resolve_referent(argument.referent)
            except KeyError:
                issues.append(
                    ValidationIssue(
                        "argument-unknown",
                        f"argument role {argument.role!r} points to an unknown referent ID: {argument.referent!r}",
                    )
                )

        return ValidationReport(not issues, tuple(issues), proposition.id)

    def render_summary(
        self,
        proposition_id: PropositionId,
    ) -> str:
        """Render a conservative natural-language summary for a proposition.

        This is an output boundary, not an assertion that the proposition is true.
        It reports the status, evidence, and uncertainty explicitly.
        """
        proposition = self.core.get_proposition(proposition_id)
        if proposition is None:
            raise KeyError(f"unknown proposition ID: {proposition_id}")
        subject = self.core.resolve_referent(proposition.subject)
        obj = self.core.resolve_referent(proposition.object)

        subject_label = getattr(subject, "label", None) or str(subject.id)
        object_label = getattr(obj, "label", None) or str(obj.id)
        assessment = self.core.assessment_for(proposition.id)
        evidence = self.core.evidence_for(proposition.id)
        evidence_text = ", ".join(
            f"{item.stance.value}:{item.source}({item.confidence:.2f})" for item in evidence
        ) if evidence else "none"
        return (
            f"{subject_label} {proposition.predicate} {object_label}. "
            f"Status: {assessment.value}; evidence: {evidence_text}; "
            f"This is a structural record only, not a claim of truth."
        )

    def inspect(self, triple_id: PropositionId) -> TripleInspection:
        """Resolve a triple and recursively inspect proposition-valued objects."""
        return self._inspect(triple_id, set())

    def compare(
        self,
        first_id: PropositionId,
        second_id: PropositionId,
    ) -> PropositionComparison:
        """Compare proposition content, excluding evidence and derivations.

        Proposition IDs are checked separately from structure. Nested
        propositions are compared recursively by their content; entity and
        event referents retain their typed identity.
        """
        first = self.core.get_proposition(first_id)
        if first is None:
            raise KeyError(f"unknown proposition ID: {first_id}")
        second = self.core.get_proposition(second_id)
        if second is None:
            raise KeyError(f"unknown proposition ID: {second_id}")
        differences = tuple(
            self._comparison_differences(first, second, "", set())
        )
        return PropositionComparison(
            first_id,
            second_id,
            first_id == second_id,
            not differences,
            differences,
        )

    def explain(self, triple_id: PropositionId) -> ReasoningTrace:
        """Return a read-only evidence and derivation trace for a proposition.

        Derivations are followed recursively through their premise IDs. A
        repeated proposition on the current derivation path is represented as
        a cycle leaf so malformed or cyclic provenance cannot recurse forever.
        """
        return self._explain(triple_id, set())

    def self_evaluate(self, proposition_id: PropositionId) -> SelfEvaluation:
        """Audit whether at least one complete, supported proof path exists.

        Derivations are alternatives: one invalid branch must not invalidate a
        separate complete proof. A provisional learning record remains an
        explicit assumption, and an empty-premise derivation is never accepted
        as a proof.
        """
        trace = self.explain(proposition_id)
        assessment = trace.statement.assessment
        learning_ids = {
            record.proposition_id for record in self._learning_records.values()
        }

        def audit(
            current: ReasoningTrace,
        ) -> tuple[bool, tuple[str, ...], tuple[str, ...]]:
            if current.cycle:
                return (
                    False,
                    (f"derivation cycle reaches {current.proposition_id}",),
                    (),
                )
            if current.proposition_id in learning_ids:
                return (
                    False,
                    (),
                    (f"provisional learning record {current.proposition_id}",),
                )

            current_assessment = current.statement.assessment
            if current_assessment is PropositionAssessment.SUPPORTED:
                # Direct supporting evidence is a complete base case. Other
                # derivations attached to this proposition are alternatives,
                # not conditions that must all be valid.
                return True, (), ()
            if current_assessment is PropositionAssessment.UNKNOWN:
                return (
                    False,
                    (
                        f"assessment is UNKNOWN: {current.proposition_id}",
                        f"no direct evidence or established proof supports {current.proposition_id}",
                    ),
                    (),
                )
            if current_assessment is PropositionAssessment.CHALLENGED:
                return (
                    False,
                    (f"assessment is CHALLENGED: {current.proposition_id}",),
                    (),
                )
            if current_assessment is PropositionAssessment.CONFLICTING:
                return (
                    False,
                    (f"evidence is conflicting: {current.proposition_id}",),
                    (),
                )

            if not current.derivations:
                return (
                    False,
                    (f"no derivation supports inferred proposition {current.proposition_id}",),
                    (),
                )

            failed_uncertainty: list[str] = []
            failed_assumptions: list[str] = []
            for derivation in current.derivations:
                branch_uncertainty: list[str] = []
                branch_assumptions: list[str] = []
                confidence_valid = True
                if not derivation.premises:
                    confidence_valid = False
                    branch_uncertainty.append(
                        f"derivation {derivation.id} has no premises"
                    )
                if derivation.confidence is None:
                    confidence_valid = False
                    branch_uncertainty.append(
                        f"derivation {derivation.id} has no confidence"
                    )
                elif derivation.confidence < 0.5:
                    confidence_valid = False
                    branch_uncertainty.append(
                        f"derivation {derivation.id} has low confidence"
                    )

                premises_valid = True
                for premise in derivation.premises:
                    valid, uncertainty, assumptions = audit(premise)
                    premises_valid = premises_valid and valid
                    branch_uncertainty.extend(uncertainty)
                    branch_assumptions.extend(assumptions)

                if confidence_valid and premises_valid:
                    # Existential proof semantics: any one complete derivation
                    # is enough, regardless of weaker alternative derivations.
                    return True, (), ()
                failed_uncertainty.extend(branch_uncertainty)
                failed_assumptions.extend(branch_assumptions)

            return (
                False,
                tuple(dict.fromkeys(failed_uncertainty)),
                tuple(dict.fromkeys(failed_assumptions)),
            )

        follows, uncertainty, assumptions = audit(trace)
        if assessment not in (
            PropositionAssessment.SUPPORTED,
            PropositionAssessment.INFERRED,
        ):
            follows = False
        return SelfEvaluation(
            proposition_id,
            assessment,
            follows,
            uncertainty,
            assumptions,
        )

    def explainability(self, proposition_id: PropositionId) -> ExplanationReport:
        """Build a human-readable provenance explanation with uncertainty left visible."""
        trace = self.explain(proposition_id)
        audit = self.self_evaluate(proposition_id)
        learning_ids = {record.proposition_id for record in self._learning_records.values()}
        steps: list[str] = []
        uncertainty: list[str] = list(audit.uncertainty)
        assumptions: list[str] = list(audit.assumptions)
        seen: set[tuple[str, PropositionId]] = set()

        def describe(current: ReasoningTrace, depth: int = 0) -> None:
            indentation = "  " * depth
            statement = current.statement
            subject = statement.subject
            subject_label = getattr(subject, "label", None)
            if subject_label is None:
                subject = self.core.resolve_referent(statement.subject)
                subject_label = getattr(subject, "label", None) or str(subject.id)
            else:
                subject_label = str(subject_label)
            object_label = None
            if isinstance(statement.object, TripleInspection):
                object_label = f"nested:{statement.object.id}"
            elif statement.object is not None and hasattr(statement.object, "id"):
                obj = statement.object
                object_label = getattr(obj, "label", None)
                if object_label is None:
                    obj = self.core.resolve_referent(statement.object)
                    object_label = getattr(obj, "label", None) or str(obj.id)
            object_text = f" {object_label}" if object_label is not None else ""
            key = (statement.predicate, current.proposition_id)
            if key not in seen:
                seen.add(key)
                steps.append(
                    f"{indentation}{subject_label} {statement.predicate}{object_text}; "
                    f"assessment={statement.assessment.value}; evidence={len(current.evidence)}"
                )
            if current.cycle:
                steps.append(f"{indentation}cycle encountered at {current.proposition_id}")
            if current.proposition_id in learning_ids:
                assumptions.append(f"provisional learning record {current.proposition_id}")
            for evidence in current.evidence:
                content = "" if evidence.content is None else f"; content={evidence.content!r}"
                steps.append(
                    f"{indentation}evidence {evidence.id}: {evidence.stance.value} "
                    f"from {evidence.source!r}; confidence={evidence.confidence:.2f}{content}"
                )
            for derivation in current.derivations:
                confidence = "unknown" if derivation.confidence is None else f"{derivation.confidence:.2f}"
                steps.append(f"{indentation}derived by {derivation.rule}; confidence={confidence}")
                for premise in derivation.premises:
                    describe(premise, depth + 1)

        describe(trace)
        return ExplanationReport(
            proposition_id,
            audit.assessment,
            audit.follows,
            tuple(dict.fromkeys(steps)),
            tuple(dict.fromkeys(uncertainty)),
            tuple(dict.fromkeys(assumptions)),
        )

    def connections(
        self,
        referent_id: ReferentId,
        *,
        supported_only: bool = False,
    ) -> tuple[TripleConnection, ...]:
        """Return triples directly connecting this referent to another.

        This is structural graph exploration, not assertion or inference.
        Nested proposition arguments remain proposition-ID endpoints; their
        contents are not flattened into the enclosing triple's connections.
        """
        self.core.resolve_referent(referent_id)
        connections: list[TripleConnection] = []
        for triple in self.triples():
            assessment = self.core.assessment_for(triple.id)
            if supported_only and assessment not in (
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            ):
                continue
            matching_arguments = tuple(
                argument
                for argument in triple.arguments
                if argument.referent == referent_id
            )
            for matched in matching_arguments:
                for other in triple.arguments:
                    if other is matched:
                        continue
                    connections.append(
                        TripleConnection(
                            triple.id,
                            triple.predicate,
                            matched.role,
                            other.referent,
                            assessment,
                            other.role,
                        )
                    )
        return tuple(connections)

    def discover_concepts(
        self,
        referent_id: ReferentId,
        *,
        supported_only: bool = False,
    ) -> tuple[ConceptDiscovery, ...]:
        """Find concepts with repeated identical observations as co-reference candidates.

        This is intentionally correlation-only: candidates are never merged or
        treated as equal, and the structural evidence remains inspectable.
        """
        self.core.resolve_referent(referent_id)
        observations: dict[ReferentId, dict[tuple[str, ReferentId | None], set[PropositionId]]] = {}
        for triple in self.triples():
            if supported_only and self.core.assessment_for(triple.id) not in (
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            ):
                continue
            if triple.subject is not None and triple.object is not None:
                observations.setdefault(triple.subject, {}).setdefault((triple.predicate, triple.object), set()).add(triple.id)

        source_observations = observations.get(referent_id, {})
        candidates: dict[ReferentId, set[tuple[str, ReferentId]]] = {}
        for (predicate, endpoint) in source_observations:
            for candidate, candidate_observations in observations.items():
                if candidate == referent_id:
                    continue
                if (predicate, endpoint) in candidate_observations:
                    candidates.setdefault(candidate, set()).add((predicate, endpoint))

        return tuple(
            ConceptDiscovery(
                referent_id,
                candidate,
                tuple(sorted({predicate for predicate, _ in matches})),
                tuple(sorted({endpoint for _, endpoint in matches}, key=str)),
            )
            for candidate, matches in sorted(candidates.items(), key=lambda item: str(item[0]))
        )

    def discover_predicates(
        self,
        *,
        minimum_support: int = 2,
        supported_only: bool = False,
    ) -> tuple[PredicateDiscovery, ...]:
        """Discover predicates with repeated usage as provisional definitions.

        Repetition is evidence for a reusable representation, not evidence for the
        predicate's meaning or truth. Definitions created from discoveries must
        therefore remain separate, provisional learning records.
        """
        if minimum_support < 1:
            raise ValueError("minimum_support must be at least 1")

        usages: dict[str, list[tuple[PropositionId, ReferentId, ReferentId | None]]] = {}
        for triple in self.triples():
            if supported_only and self.core.assessment_for(triple.id) not in (
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            ):
                continue
            if triple.subject is not None:
                usages.setdefault(triple.predicate.casefold(), []).append(
                    (triple.id, triple.subject, triple.object)
                )

        discoveries: list[PredicateDiscovery] = []
        for predicate_key, records in usages.items():
            if len(records) < minimum_support:
                continue
            canonical_predicate = next(
                triple.predicate
                for triple in self.triples()
                if triple.predicate.casefold() == predicate_key
            )
            discoveries.append(
                PredicateDiscovery(
                    canonical_predicate,
                    tuple(triple_id for triple_id, _, _ in records),
                    tuple(sorted({subject for _, subject, _ in records}, key=str)),
                    tuple(sorted({obj for _, _, obj in records if obj is not None}, key=str)),
                    tuple(self._example_text_for(triple) for triple in self.triples() if triple.predicate.casefold() == predicate_key),
                )
            )
        return tuple(sorted(discoveries, key=lambda discovery: discovery.predicate.casefold()))

    def propose_predicate_definitions(
        self,
        discoveries: tuple[PredicateDiscovery, ...] | list[PredicateDiscovery],
        *,
        source: str = "predicate discovery",
        confidence: float | None = None,
    ) -> tuple[PredicateDefinition, ...]:
        """Materialize repeated usage as provisional predicate definitions."""
        if not source.strip():
            raise ValueError("source must not be empty")
        if confidence is not None and not 0.0 <= confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")

        definitions: list[PredicateDefinition] = []
        for discovery in discoveries:
            supporting_confidence = confidence
            if supporting_confidence is None:
                supporting_confidence = min(0.9, 0.5 + 0.1 * (len(discovery.supporting_triples) - 1))
            definitions.append(
                self.learn_predicate(
                    discovery.predicate,
                    examples=discovery.examples,
                    source=source,
                    confidence=supporting_confidence,
                    notes="candidate definition from repeated observed predicate usage; semantics not established",
                )
            )
        return tuple(definitions)

    def discover_relationships(
        self,
        referent_id: ReferentId,
        *,
        supported_only: bool = False,
    ) -> tuple[RelationshipDiscovery, ...]:
        """Find provisional structural links whose endpoints share a neighbor.

        This is graph discovery, not predicate inference or truth establishment.
        A candidate records the shared neighbor and predicates observed, and may
        therefore be inspected or held as a hypothesis without becoming a claim.
        """
        self.core.resolve_referent(referent_id)

        direct_endpoints: set[tuple[str, ReferentId]] = set()
        for triple in self.triples():
            if supported_only and self.core.assessment_for(triple.id) not in (
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            ):
                continue
            if triple.subject == referent_id and triple.object is not None:
                direct_endpoints.add((triple.predicate, triple.object))
            if triple.object == referent_id and triple.subject is not None:
                direct_endpoints.add((triple.predicate, triple.subject))

        candidates: dict[tuple[ReferentId, ReferentId, ReferentId], set[str]] = {}
        for predicate, shared_via in direct_endpoints:
            other_endpoints: set[ReferentId] = set()
            for triple in self.triples():
                if supported_only and self.core.assessment_for(triple.id) not in (
                    PropositionAssessment.SUPPORTED,
                    PropositionAssessment.INFERRED,
                ):
                    continue
                if triple.predicate != predicate:
                    continue
                if triple.subject == shared_via and triple.object is not None:
                    other_endpoints.add(triple.object)
                if triple.object == shared_via and triple.subject is not None:
                    other_endpoints.add(triple.subject)

            for other in other_endpoints:
                if other == referent_id:
                    continue
                key = tuple(sorted((referent_id, other), key=str)) + (shared_via,)
                candidates.setdefault(key, set()).add(predicate)

        discoveries = []
        for first, second, shared_via in sorted(candidates, key=lambda key: tuple(map(str, key))):
            discoveries.append(
                RelationshipDiscovery(
                    first,
                    second,
                    shared_via,
                    tuple(sorted(candidates[(first, second, shared_via)])),
                )
            )
        return tuple(discoveries)

    def propose_relationship_hypotheses(
        self,
        discoveries: tuple[RelationshipDiscovery, ...] | list[RelationshipDiscovery],
        *,
        candidate_predicate: str = "RELATED_TO",
        source: str = "relationship discovery",
        confidence: float = 0.5,
    ) -> tuple[RelationshipHypothesis, ...]:
        """Materialize structural discoveries as explicitly provisional learning records.

        Discovery does not assert a relationship. Each returned hypothesis remains
        unknown in the canonical core until separate evidence and approval are supplied.
        """
        if not candidate_predicate.strip():
            raise ValueError("candidate predicate must not be empty")
        if not source.strip():
            raise ValueError("source must not be empty")
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("confidence must be between 0 and 1")

        hypotheses: list[RelationshipHypothesis] = []
        for discovery in discoveries:
            record = self.record_hypothesis(
                discovery.first,
                candidate_predicate,
                discovery.second,
                source=source,
                confidence=confidence,
                notes=(
                    "proposed from shared endpoint "
                    f"{discovery.shared_via} using observed predicates "
                    f"{', '.join(discovery.predicates)}; not established"
                ),
            )
            hypotheses.append(RelationshipHypothesis(discovery, candidate_predicate, record))
        return tuple(hypotheses)

    def walk(
        self,
        start: ReferentId,
        *,
        max_depth: int = 2,
        supported_only: bool = False,
    ) -> tuple[TraversalVisit, ...]:
        """Breadth-first traverse connected triple endpoints.

        Each referent is returned once at its shortest discovered path, with
        triple IDs, predicates, endpoint roles, and epistemic assessments
        retained on every step. Proposition-valued endpoints are not expanded
        into their internal subject/object; callers can inspect them explicitly.
        """
        if isinstance(max_depth, bool) or not isinstance(max_depth, int):
            raise TypeError("max_depth must be an integer")
        if max_depth < 0:
            raise ValueError("max_depth must not be negative")
        self.core.resolve_referent(start)

        visits = [TraversalVisit(start, 0, ())]
        visited = {start}
        queue = [visits[0]]
        cursor = 0
        while cursor < len(queue):
            current = queue[cursor]
            cursor += 1
            if current.depth >= max_depth:
                continue
            for connection in self.connections(
                current.referent_id,
                supported_only=supported_only,
            ):
                neighbor = connection.other_referent
                if neighbor in visited:
                    continue
                from_role = connection.matched_role
                to_role = connection.other_role
                step = TraversalStep(
                    connection.triple_id,
                    connection.predicate,
                    current.referent_id,
                    neighbor,
                    from_role,
                    to_role,
                    connection.assessment,
                )
                visit = TraversalVisit(
                    neighbor,
                    current.depth + 1,
                    (*current.path, step),
                )
                visited.add(neighbor)
                visits.append(visit)
                queue.append(visit)
        return tuple(visits)

    def cbyte(
        self,
        start: ReferentId,
        end: ReferentId,
        *,
        max_depth: int = 2,
        supported_only: bool = False,
    ) -> CByte:
        """Return the shortest structural path as an explicit CByte."""
        if start == end:
            self.core.resolve_referent(start)
            return CByte(start, end, ())
        for visit in self.walk(start, max_depth=max_depth, supported_only=supported_only):
            if visit.referent_id == end:
                return CByte(start, end, visit.path)
        raise KeyError(f"no CByte connects {start} to {end} within depth {max_depth}")

    def cbranch(
        self,
        root: ReferentId,
        *,
        max_depth: int = 2,
        supported_only: bool = False,
    ) -> CBranch:
        """Return the bounded, shared-reference traversal network for a root."""
        visits = self.walk(root, max_depth=max_depth, supported_only=supported_only)
        return CBranch(root, visits)

    def relevant(
        self,
        start: ReferentId,
        *,
        predicate: str | None = None,
        max_depth: int = 2,
        supported_only: bool = False,
    ) -> tuple[Triple, ...]:
        """Return triples reachable from a referent by nearby structural links.

        This is a bounded relevance query: it follows connected triples out from
        ``start`` up to ``max_depth`` hops and returns each distinct triple once.
        The result can be filtered by exact predicate matching and by support
        status without deriving any new knowledge.
        """
        if isinstance(max_depth, bool) or not isinstance(max_depth, int):
            raise TypeError("max_depth must be an integer")
        if max_depth < 0:
            raise ValueError("max_depth must not be negative")
        if predicate is not None and not predicate.strip():
            raise ValueError("predicate must not be empty")

        self.core.resolve_referent(start)
        seen: set[ReferentId] = {start}
        frontier: set[ReferentId] = {start}
        matches: list[PropositionId] = []
        for _ in range(max_depth):
            next_frontier: set[ReferentId] = set()
            for referent in frontier:
                for connection in self.connections(referent, supported_only=supported_only):
                    if predicate is None or connection.predicate == predicate:
                        if connection.triple_id not in matches:
                            matches.append(connection.triple_id)
                    neighbor = connection.other_referent
                    if neighbor not in seen:
                        seen.add(neighbor)
                        next_frontier.add(neighbor)
            frontier = next_frontier
            if not frontier:
                break

        return tuple(
            triple
            for triple_id in sorted(matches, key=str)
            if (triple := self.core.get_triple(triple_id)) is not None
        )

    def related(
        self,
        start: ReferentId,
        *,
        predicate: str | None = None,
        max_depth: int = 2,
        supported_only: bool = False,
    ) -> tuple[Triple, ...]:
        """Alias for ``relevant`` used by higher-level retrieval layers."""
        return self.relevant(
            start,
            predicate=predicate,
            max_depth=max_depth,
            supported_only=supported_only,
        )

    def evidence_summary(
        self,
        *,
        supported_only: bool = False,
    ) -> tuple[EvidenceSummary, ...]:
        """Summarize the explicit evidence and assessment state on each triple.

        This keeps uncertainty visible without converting a nested proposition
        into a fact. A proposition is treated as uncertain when it has mixed
        support/challenge evidence or when its assessment remains unknown or
        challenged despite evidence being attached.
        """
        summaries: list[EvidenceSummary] = []
        for triple in self.triples():
            evidence = self.core.evidence_for(triple.id)
            supporting = tuple(
                item for item in evidence if item.stance is EvidenceStance.SUPPORTS
            )
            challenging = tuple(
                item for item in evidence if item.stance is EvidenceStance.CHALLENGES
            )
            assessment = self.core.assessment_for(triple.id)
            if supported_only and assessment not in (
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            ):
                continue
            reasons: list[str] = []
            if assessment is PropositionAssessment.UNKNOWN:
                reasons.append("no supporting or challenging evidence")
            elif assessment is PropositionAssessment.CHALLENGED:
                reasons.append("only challenging direct evidence")
            elif assessment is PropositionAssessment.CONFLICTING:
                reasons.append("supporting and challenging evidence coexist")
            elif supporting and challenging:
                reasons.append("supporting and challenging evidence coexist")
            summaries.append(
                EvidenceSummary(
                    triple.id,
                    assessment,
                    supporting,
                    challenging,
                    tuple(dict.fromkeys(item.source for item in supporting)),
                    tuple(dict.fromkeys(item.source for item in challenging)),
                    tuple(item.confidence for item in evidence),
                    tuple(reasons),
                )
            )
        return tuple(summaries)

    def uncertain_propositions(
        self,
        *,
        supported_only: bool = False,
    ) -> tuple[EvidenceSummary, ...]:
        """Return the subset of triples whose evidence state remains uncertain."""
        return tuple(
            summary
            for summary in self.evidence_summary(supported_only=supported_only)
            if summary.uncertain
        )

    def find_potential_conflicts(
        self,
        opposing_predicates: Mapping[str, str],
        *,
        supported_only: bool = False,
    ) -> tuple[PotentialConflict, ...]:
        """Find matching endpoints under caller-declared opposing predicates.

        Predicate opposition is not inferred by Eru. The mapping explicitly
        declares which predicate pairs should be compared. Results are only
        potential conflicts because this triple model has no temporal or
        contextual qualifiers with which to determine whether both claims
        could be true in different circumstances.
        """
        normalized_pairs: set[tuple[str, str]] = set()
        for predicate, opposing in opposing_predicates.items():
            if not predicate.strip() or not opposing.strip():
                raise ValueError("opposing predicate names must not be empty")
            if predicate == opposing:
                raise ValueError("a predicate cannot oppose itself")
            normalized_pairs.add(tuple(sorted((predicate, opposing))))

        candidates: dict[tuple[PropositionId, PropositionId], PotentialConflict] = {}
        triples_by_key: dict[
            tuple[ReferentId, str, ReferentId],
            list[Triple],
        ] = {}
        for triple in self.triples():
            subject = triple.subject
            obj = triple.object
            if subject is None or obj is None:
                continue
            assessment = self.core.assessment_for(triple.id)
            if supported_only and assessment not in (
                PropositionAssessment.SUPPORTED,
                PropositionAssessment.INFERRED,
            ):
                continue
            triples_by_key.setdefault(
                (subject, triple.predicate, obj),
                [],
            ).append(triple)

        for subject, predicate, obj in triples_by_key:
            for first_predicate, opposing_predicate in normalized_pairs:
                if predicate == first_predicate:
                    other_predicate = opposing_predicate
                elif predicate == opposing_predicate:
                    other_predicate = first_predicate
                else:
                    continue
                for first in triples_by_key[(subject, predicate, obj)]:
                    for second in triples_by_key.get((subject, other_predicate, obj), ()):
                        first_id, second_id = sorted(
                            (first.id, second.id),
                            key=str,
                        )
                        if first_id == first.id:
                            left, right = first, second
                        else:
                            left, right = second, first
                        def _claim_scope(proposition_id: PropositionId) -> tuple[str | None, str | None, str | None]:
                            revisions = self.core.revisions_for(proposition_id)
                            if not revisions:
                                return None, None, None
                            latest = revisions[-1]
                            return latest.context, latest.valid_from, latest.valid_until

                        first_context, first_valid_from, first_valid_until = _claim_scope(left.id)
                        second_context, second_valid_from, second_valid_until = _claim_scope(right.id)
                        candidates[(first_id, second_id)] = PotentialConflict(
                            left.id,
                            left.predicate,
                            self.core.assessment_for(left.id),
                            self.core.evidence_for(left.id),
                            right.id,
                            right.predicate,
                            self.core.assessment_for(right.id),
                            self.core.evidence_for(right.id),
                            subject,
                            obj,
                            first_context,
                            first_valid_from,
                            first_valid_until,
                            second_context,
                            second_valid_from,
                            second_valid_until,
                        )
        return tuple(
            candidates[key]
            for key in sorted(candidates, key=lambda pair: (str(pair[0]), str(pair[1])))
        )

    def conflict_summary(
        self,
        opposing_predicates: Mapping[str, str],
        *,
        supported_only: bool = False,
    ) -> tuple[ConflictSummary, ...]:
        """Summarize candidate conflicts by their recorded evidence state.

        The summary remains conservative: it records the support/challenge counts
        on the candidate pair but does not treat a structural candidate as a
        definitive contradiction without additional adjudication.
        """
        summaries: list[ConflictSummary] = []
        for candidate in self.find_potential_conflicts(
            opposing_predicates,
            supported_only=supported_only,
        ):
            first_support = sum(
                1
                for evidence in candidate.first_evidence
                if evidence.stance is EvidenceStance.SUPPORTS
            )
            first_challenge = sum(
                1
                for evidence in candidate.first_evidence
                if evidence.stance is EvidenceStance.CHALLENGES
            )
            second_support = sum(
                1
                for evidence in candidate.second_evidence
                if evidence.stance is EvidenceStance.SUPPORTS
            )
            second_challenge = sum(
                1
                for evidence in candidate.second_evidence
                if evidence.stance is EvidenceStance.CHALLENGES
            )
            total_support = first_support + second_support
            total_challenge = first_challenge + second_challenge
            status = "POTENTIAL"

            contexts_distinct = (
                candidate.first_context is not None
                and candidate.second_context is not None
                and candidate.first_context.casefold() != candidate.second_context.casefold()
            )
            temporally_disjoint = False
            if candidate.first_valid_until and candidate.second_valid_from:
                try:
                    first_end = datetime.fromisoformat(candidate.first_valid_until.replace("Z", "+00:00"))
                    second_start = datetime.fromisoformat(candidate.second_valid_from.replace("Z", "+00:00"))
                    temporally_disjoint = first_end < second_start
                except (TypeError, ValueError):
                    pass
            if not temporally_disjoint and candidate.second_valid_until and candidate.first_valid_from:
                try:
                    second_end = datetime.fromisoformat(candidate.second_valid_until.replace("Z", "+00:00"))
                    first_start = datetime.fromisoformat(candidate.first_valid_from.replace("Z", "+00:00"))
                    temporally_disjoint = second_end < first_start
                except (TypeError, ValueError):
                    pass

            if temporally_disjoint:
                status = "TEMPORALLY_DISJOINT"
            elif contexts_distinct:
                status = "CONTEXTUALLY_SEPARATE"
            elif total_support and total_challenge:
                status = "EVIDENCE_CONFLICT"
            uncertain = status not in ("TEMPORALLY_DISJOINT", "CONTEXTUALLY_SEPARATE") and total_support > 0 and total_challenge > 0
            summaries.append(
                ConflictSummary(
                    candidate=candidate,
                    status=status,
                    supporting_evidence=total_support,
                    challenging_evidence=total_challenge,
                    uncertain=uncertain,
                )
            )
        return tuple(summaries)

    def polarity_conflicts(self) -> tuple[PolarityConflict, ...]:
        """Find exact-frame positive/negative claim pairs without resolving them.

        Predicate, named argument roles and referents, quantification, scope,
        and context must all match. Unknown evidence remains visible as a
        potential conflict and is not silently promoted to a contradiction.
        """
        grouped: dict[tuple[object, ...], dict[Polarity, list[Proposition]]] = {}
        for proposition in self.core.propositions():
            if proposition.polarity not in (Polarity.POSITIVE, Polarity.NEGATIVE):
                continue
            key = (
                proposition.predicate.casefold(),
                tuple((argument.role, argument.referent) for argument in proposition.arguments),
                proposition.scope,
                proposition.quantification,
                proposition.context,
            )
            grouped.setdefault(key, {}).setdefault(proposition.polarity, []).append(proposition)

        results: list[PolarityConflict] = []
        for key, polarities in grouped.items():
            for positive in polarities.get(Polarity.POSITIVE, ()):
                for negative in polarities.get(Polarity.NEGATIVE, ()):
                    results.append(PolarityConflict(
                        positive.id,
                        self.core.assessment_for(positive.id),
                        self.core.evidence_for(positive.id),
                        negative.id,
                        self.core.assessment_for(negative.id),
                        self.core.evidence_for(negative.id),
                        positive.context,
                    ))
        return tuple(sorted(results, key=lambda item: (str(item.positive_id), str(item.negative_id))))

    def add_evidence(
        self,
        triple_id: PropositionId,
        stance: EvidenceStance,
        source: str,
        confidence: float,
        *,
        content: str | None = None,
        origin: EvidenceOrigin = EvidenceOrigin.UNSPECIFIED,
    ) -> Evidence:
        """Explicitly attach evidence to this proposition, never its children."""
        return self.core.create_evidence(
            triple_id,
            stance,
            source,
            confidence,
            content=content,
            origin=origin,
        )

    @staticmethod
    def _referent_id(value: TripleValue) -> ReferentId:
        if isinstance(value, CBit):
            return value.id
        if isinstance(value, (Concept, Event, Proposition)):
            return value.id
        return value

    def _example_text_for(self, triple: Triple) -> str:
        subject = self.core.resolve_referent(triple.subject)
        obj = self.core.resolve_referent(triple.object)
        subject_label = getattr(subject, "label", None) or str(subject.id)
        object_label = getattr(obj, "label", None) or str(obj.id)
        return f"{subject_label} {triple.predicate} {object_label}"

    def _inspect(
        self,
        triple_id: PropositionId,
        active: set[PropositionId],
    ) -> TripleInspection:
        if triple_id in active:
            raise ValueError(f"cyclic triple reference encountered: {triple_id}")
        triple = self.core.get_triple(triple_id)
        if triple is None:
            raise KeyError(f"unknown triple ID: {triple_id}")
        if triple.subject is None or triple.object is None:
            raise ValueError(f"proposition is not triple-shaped: {triple_id}")

        active.add(triple_id)
        subject = self.core.resolve_referent(triple.subject)
        object_referent = self.core.resolve_referent(triple.object)
        inspected_object: Concept | Event | TripleInspection
        if isinstance(object_referent, Proposition):
            inspected_object = self._inspect(object_referent.id, active)
        else:
            inspected_object = object_referent
        active.remove(triple_id)
        return TripleInspection(
            triple.id,
            subject,
            triple.predicate,
            inspected_object,
            self.core.assessment_for(triple.id),
            components=(
                cbit.components
                if (cbit := self.core.get_cbit(triple_id)) is not None
                else ()
            ),
        )

    def _explain(
        self,
        triple_id: PropositionId,
        active: set[PropositionId],
    ) -> ReasoningTrace:
        triple = self.core.get_triple(triple_id)
        if triple is None:
            raise KeyError(f"unknown triple ID: {triple_id}")
        statement = self.inspect(triple_id)
        evidence = self.core.evidence_for(triple_id)
        if triple_id in active:
            return ReasoningTrace(
                triple_id,
                statement,
                evidence,
                (),
                cycle=True,
            )

        active.add(triple_id)
        derivation_traces = tuple(
            DerivationTrace(
                derivation.id,
                derivation.rule,
                derivation.confidence,
                tuple(
                    self._explain(premise_id, active)
                    for premise_id in derivation.premises
                ),
            )
            for derivation in self.core.derivations_for(triple_id)
        )
        active.remove(triple_id)
        return ReasoningTrace(
            triple_id,
            statement,
            evidence,
            derivation_traces,
        )

    def _comparison_differences(
        self,
        first: Proposition,
        second: Proposition,
        prefix: str,
        active: set[tuple[PropositionId, PropositionId]],
    ) -> list[PropositionDifference]:
        pair = (first.id, second.id)
        if pair in active:
            return []
        active.add(pair)
        differences: list[PropositionDifference] = []
        for field_name in ("predicate", "polarity", "scope", "quantification"):
            first_value = getattr(first, field_name)
            second_value = getattr(second, field_name)
            if first_value != second_value:
                differences.append(
                    PropositionDifference(
                        f"{prefix}{field_name}",
                        first_value,
                        second_value,
                    )
                )

        first_arguments: dict[str, list[ReferentId]] = {}
        second_arguments: dict[str, list[ReferentId]] = {}
        for argument in first.arguments:
            first_arguments.setdefault(argument.role, []).append(argument.referent)
        for argument in second.arguments:
            second_arguments.setdefault(argument.role, []).append(argument.referent)
        for role in sorted(first_arguments.keys() | second_arguments.keys()):
            first_values = first_arguments.get(role, [])
            second_values = second_arguments.get(role, [])
            for index in range(max(len(first_values), len(second_values))):
                path = f"{prefix}arguments.{role}[{index}]"
                if index >= len(first_values):
                    differences.append(
                        PropositionDifference(path, None, second_values[index])
                    )
                    continue
                if index >= len(second_values):
                    differences.append(
                        PropositionDifference(path, first_values[index], None)
                    )
                    continue

                first_id = first_values[index]
                second_id = second_values[index]
                first_referent = self.core.resolve_referent(first_id)
                second_referent = self.core.resolve_referent(second_id)
                if isinstance(first_referent, Proposition) and isinstance(
                    second_referent,
                    Proposition,
                ):
                    differences.extend(
                        self._comparison_differences(
                            first_referent,
                            second_referent,
                            f"{path}.",
                            active,
                        )
                    )
                elif type(first_referent) is not type(second_referent) or first_id != second_id:
                    differences.append(
                        PropositionDifference(path, first_id, second_id)
                    )
        active.remove(pair)
        return differences
