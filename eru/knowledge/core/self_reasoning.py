"""Persisted, explicitly attributed self-model and reflection records."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from uuid import uuid4

from eru.knowledge.core.hypotheses import (
    HypothesisRegistry,
    HypothesisRevision,
    HypothesisStatus,
)
from eru.knowledge.core.emotional_reasoning import (
    EmotionalInterpretation,
    EmotionalStateRecord,
    MotivationRecord as AffectiveMotivationRecord,
    PreferenceRecord,
)
from eru.knowledge.core.semantic_core import (
    ConceptId,
    PropositionAssessment,
    PropositionId,
)
from eru.knowledge.core.triple_reasoner import TripleReasoner


class CapabilityStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"
    UNKNOWN = "UNKNOWN"


class DecisionAssessment(str, Enum):
    EFFECTIVE = "EFFECTIVE"
    INEFFECTIVE = "INEFFECTIVE"
    UNCERTAIN = "UNCERTAIN"


@dataclass(frozen=True)
class SelfModelCandidate:
    id: str
    self_id: str
    aspect: str
    interpretation: str
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None
    hypothesis_id: str


@dataclass(frozen=True)
class CapabilityDeclaration:
    id: str
    capability: str
    status: CapabilityStatus
    limitations: tuple[str, ...]
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class MotivationRecord:
    id: str
    decision_id: str
    goal_id: str
    reasons: tuple[str, ...]
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class DecisionReflection:
    id: str
    decision_id: str
    assessment: DecisionAssessment
    rationale: str
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None


@dataclass(frozen=True)
class BeliefRevisionCandidate:
    id: str
    previous_proposition_id: str
    interpretation: str
    reason: str
    source: str
    evidence_ids: tuple[str, ...]
    context: str | None
    hypothesis_id: str


@dataclass(frozen=True)
class BeliefRevisionReview:
    candidate: BeliefRevisionCandidate
    status: HypothesisStatus
    history: tuple[HypothesisRevision, ...]


@dataclass(frozen=True)
class SelfReflectionReport:
    """A filtered view of explicit self-records, not an inferred inner state."""

    context: str | None
    subject_id: str | None
    decision_id: str | None
    previous_proposition_id: str | None
    current_proposition_assessment: PropositionAssessment | None
    self_model_candidates: tuple[SelfModelCandidate, ...]
    capability_declarations: tuple[CapabilityDeclaration, ...]
    motivations: tuple[MotivationRecord, ...]
    decision_reflections: tuple[DecisionReflection, ...]
    belief_revisions: tuple[BeliefRevisionReview, ...]
    emotional_states: tuple[EmotionalStateRecord, ...]
    emotional_interpretations: tuple[EmotionalInterpretation, ...]
    affective_motivations: tuple[AffectiveMotivationRecord, ...]
    preferences: tuple[PreferenceRecord, ...]
    basis_note: str = (
        "This report contains attributed records and candidate revisions; "
        "it does not infer a motive or silently apply a belief revision."
    )


class SelfReasoningLedger:
    """Keep self-descriptions, evaluations, and revisions attributed and reviewable."""

    FORMAT = "eru.self-reasoning-ledger"
    VERSION = 1

    def __init__(self) -> None:
        self._model: dict[str, SelfModelCandidate] = {}
        self._capabilities: dict[str, CapabilityDeclaration] = {}
        self._motivations: dict[str, MotivationRecord] = {}
        self._decision_reflections: dict[str, DecisionReflection] = {}
        self._belief_revisions: dict[str, BeliefRevisionCandidate] = {}

    def propose_self_model(
        self,
        self_id: str,
        aspect: str,
        interpretation: str,
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
        hypotheses: HypothesisRegistry,
    ) -> SelfModelCandidate:
        _require_text(self_id, "self ID")
        _require_text(aspect, "self-model aspect")
        _require_text(interpretation, "self-model interpretation")
        _require_text(source, "source")
        evidence = _unique_text(evidence_ids, "evidence IDs", allow_empty=True)
        hypothesis = hypotheses.propose(
            "SELF_MODEL",
            f"{self_id}:{aspect.strip().upper()}",
            interpretation,
            context=context,
        )
        item = SelfModelCandidate(
            str(uuid4()), self_id, aspect.strip().upper(), interpretation.strip(),
            source.strip(), evidence, context, hypothesis.id,
        )
        self._model[item.id] = item
        return item

    def declare_capability(
        self,
        capability: str,
        status: CapabilityStatus,
        limitations: tuple[str, ...],
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> CapabilityDeclaration:
        _require_text(capability, "capability")
        _require_text(source, "source")
        if not isinstance(status, CapabilityStatus):
            raise TypeError("capability status must be a CapabilityStatus")
        item = CapabilityDeclaration(
            str(uuid4()), capability.strip(), status,
            _unique_text(limitations, "capability limitations", allow_empty=True),
            source.strip(), _unique_text(evidence_ids, "evidence IDs", allow_empty=True),
            context,
        )
        self._capabilities[item.id] = item
        return item

    def capability_assessments(
        self, *, context: str | None
    ) -> tuple[CapabilityDeclaration, ...]:
        return tuple(
            item for item in self._capabilities.values() if item.context == context
        )

    def record_motivation(
        self,
        decision_id: str,
        goal_id: str,
        reasons: tuple[str, ...],
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> MotivationRecord:
        _require_text(decision_id, "decision ID")
        _require_text(goal_id, "goal ID")
        _require_text(source, "source")
        item = MotivationRecord(
            str(uuid4()), decision_id.strip(), goal_id.strip(),
            _unique_text(reasons, "motivation reasons"),
            source.strip(), _unique_text(evidence_ids, "evidence IDs", allow_empty=True),
            context,
        )
        self._motivations[item.id] = item
        return item

    def reflect_on_decision(
        self,
        decision_id: str,
        assessment: DecisionAssessment,
        rationale: str,
        *,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
    ) -> DecisionReflection:
        _require_text(decision_id, "decision ID")
        _require_text(rationale, "decision reflection rationale")
        _require_text(source, "source")
        if not isinstance(assessment, DecisionAssessment):
            raise TypeError("decision assessment must be a DecisionAssessment")
        item = DecisionReflection(
            str(uuid4()), decision_id.strip(), assessment, rationale.strip(),
            source.strip(), _unique_text(evidence_ids, "evidence IDs", allow_empty=True),
            context,
        )
        self._decision_reflections[item.id] = item
        return item

    def propose_belief_revision(
        self,
        previous_proposition_id: str,
        interpretation: str,
        reason: str,
        *,
        target_kind: str,
        source: str,
        evidence_ids: tuple[str, ...],
        context: str | None,
        hypotheses: HypothesisRegistry,
    ) -> BeliefRevisionCandidate:
        _require_text(previous_proposition_id, "previous proposition ID")
        _require_text(interpretation, "revised interpretation")
        _require_text(reason, "revision reason")
        _require_text(source, "source")
        hypothesis = hypotheses.propose(
            target_kind,
            previous_proposition_id,
            interpretation.strip(),
            context=context,
        )
        item = BeliefRevisionCandidate(
            str(uuid4()), previous_proposition_id, interpretation.strip(),
            reason.strip(), source.strip(),
            _unique_text(evidence_ids, "evidence IDs", allow_empty=True),
            context, hypothesis.id,
        )
        self._belief_revisions[item.id] = item
        return item

    def self_model(self, *, context: str | None) -> tuple[SelfModelCandidate, ...]:
        return tuple(item for item in self._model.values() if item.context == context)

    @property
    def motivations(self) -> tuple[MotivationRecord, ...]:
        return tuple(self._motivations.values())

    @property
    def decision_reflections(self) -> tuple[DecisionReflection, ...]:
        return tuple(self._decision_reflections.values())

    @property
    def belief_revisions(self) -> tuple[BeliefRevisionCandidate, ...]:
        return tuple(self._belief_revisions.values())

    def to_dict(self) -> dict[str, object]:
        return {
            "format": self.FORMAT,
            "version": self.VERSION,
            "model": [_record_dict(item) for item in self._model.values()],
            "capabilities": [
                {**_record_dict(item), "status": item.status.value}
                for item in self._capabilities.values()
            ],
            "motivations": [_record_dict(item) for item in self._motivations.values()],
            "decision_reflections": [
                {
                    **_record_dict(item),
                    "assessment": item.assessment.value,
                }
                for item in self._decision_reflections.values()
            ],
            "belief_revisions": [
                _record_dict(item) for item in self._belief_revisions.values()
            ],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "SelfReasoningLedger":
        if payload.get("format") != cls.FORMAT or payload.get("version") != cls.VERSION:
            raise ValueError("unsupported self-reasoning snapshot")
        ledger = cls()
        collections: tuple[tuple[str, type, dict], ...] = (
            ("model", SelfModelCandidate, ledger._model),
            ("capabilities", CapabilityDeclaration, ledger._capabilities),
            ("motivations", MotivationRecord, ledger._motivations),
            ("decision_reflections", DecisionReflection, ledger._decision_reflections),
            ("belief_revisions", BeliefRevisionCandidate, ledger._belief_revisions),
        )
        for name, record_type, target in collections:
            records = payload.get(name)
            if not isinstance(records, list):
                raise TypeError(f"self-reasoning {name} must be a list")
            for raw in records:
                if not isinstance(raw, dict):
                    raise TypeError(f"self-reasoning {name} entries must be objects")
                fields = dict(raw)
                for key in ("evidence_ids", "limitations", "reasons"):
                    if key in fields:
                        fields[key] = tuple(fields[key])
                if name == "capabilities":
                    fields["status"] = CapabilityStatus(fields["status"])
                elif name == "decision_reflections":
                    fields["assessment"] = DecisionAssessment(fields["assessment"])
                item = record_type(**fields)
                if item.id in target:
                    raise ValueError(f"duplicate self-reasoning record ID: {item.id}")
                target[item.id] = item
        return ledger

    def validate_references(
        self, reasoner: TripleReasoner, hypotheses: HypothesisRegistry
    ) -> None:
        core = reasoner.core
        known_evidence = {
            str(evidence.id)
            for proposition in core.propositions()
            for evidence in core.evidence_for(proposition.id)
        }

        def check_evidence(values: tuple[str, ...]) -> None:
            if any(value not in known_evidence for value in values):
                raise ValueError("self-reasoning snapshot references unknown evidence")

        for item in self._model.values():
            if core.get_concept(ConceptId(item.self_id)) is None:
                raise ValueError("self-model snapshot references an unknown concept")
            check_evidence(item.evidence_ids)
            _check_hypothesis(hypotheses, item.hypothesis_id)
        for item in self._capabilities.values():
            check_evidence(item.evidence_ids)
        for item in self._motivations.values():
            check_evidence(item.evidence_ids)
        for item in self._decision_reflections.values():
            check_evidence(item.evidence_ids)
        for item in self._belief_revisions.values():
            if core.get_proposition(PropositionId(item.previous_proposition_id)) is None:
                raise ValueError("belief revision references an unknown prior proposition")
            check_evidence(item.evidence_ids)
            _check_hypothesis(hypotheses, item.hypothesis_id)


def _check_hypothesis(hypotheses: HypothesisRegistry, hypothesis_id: str) -> None:
    try:
        hypotheses.get(hypothesis_id)
    except KeyError:
        raise ValueError("self-reasoning snapshot references an unknown hypothesis") from None


def _record_dict(record: object) -> dict[str, object]:
    return {
        key: (list(value) if isinstance(value, tuple) else value)
        for key, value in vars(record).items()
    }


def _require_text(value: str, name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must not be empty")


def _unique_text(
    values: tuple[str, ...], name: str, *, allow_empty: bool = False
) -> tuple[str, ...]:
    if not isinstance(values, tuple):
        raise TypeError(f"{name} must be a tuple")
    normalized = tuple(_require_normalized(item, name) for item in values)
    if not allow_empty and not normalized:
        raise ValueError(f"{name} must not be empty")
    if len(set(normalized)) != len(normalized):
        raise ValueError(f"{name} must be unique")
    return normalized


def _require_normalized(value: str, name: str) -> str:
    _require_text(value, name)
    return value.strip()
