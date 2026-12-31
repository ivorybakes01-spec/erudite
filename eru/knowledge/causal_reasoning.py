"""Conservative causal assessment over canonical propositions and evidence.

This module classifies what the available records warrant. It never turns
sequence, co-occurrence, testimony, or a mechanism proposal into a causal fact.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from eru.knowledge.core.semantic_core import (
    Evidence,
    EvidenceStance,
    PropositionAssessment,
    PropositionId,
    SemanticCore,
)


class CausalAssessmentKind(str, Enum):
    INSUFFICIENT = "INSUFFICIENT"
    TEMPORAL_PRECEDENCE_ONLY = "TEMPORAL_PRECEDENCE_ONLY"
    CO_OCCURRENCE_ONLY = "CO_OCCURRENCE_ONLY"
    REPORTED_ATTRIBUTION = "REPORTED_ATTRIBUTION"
    MECHANISM_BACKED_CANDIDATE = "MECHANISM_BACKED_CANDIDATE"


@dataclass(frozen=True)
class CausalMechanism:
    """A reviewed, explicit mechanism proposal; not a truth assertion."""

    mechanism_id: str
    cause_id: PropositionId
    effect_id: PropositionId
    rule: str
    description: str
    required_premise_ids: tuple[PropositionId, ...]
    reviewed_by: str
    review_reason: str
    context: str | None = None

    def __post_init__(self) -> None:
        for name in ("mechanism_id", "rule", "description", "reviewed_by", "review_reason"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} must not be empty")
        if not self.required_premise_ids:
            raise ValueError("a causal mechanism requires at least one premise")
        if len(set(self.required_premise_ids)) != len(self.required_premise_ids):
            raise ValueError("causal mechanism premises must be unique")
        if self.cause_id in self.required_premise_ids or self.effect_id in self.required_premise_ids:
            raise ValueError("causal endpoints cannot be their own mechanism premises")
        if self.cause_id == self.effect_id:
            raise ValueError("cause and effect must be different propositions")


@dataclass(frozen=True)
class CausalAssessment:
    kind: CausalAssessmentKind
    cause_id: PropositionId
    effect_id: PropositionId
    temporal_order: str
    evidence_ids: tuple[str, ...]
    premise_ids: tuple[PropositionId, ...]
    alternative_cause_ids: tuple[PropositionId, ...]
    mechanism_id: str | None
    gaps: tuple[str, ...]
    explanation: str
    causal_conclusion_established: bool = False


def _aware(value: datetime | None, name: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, datetime):
        raise TypeError(f"{name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _active_evidence(core: SemanticCore, ids: tuple[str, ...]) -> tuple[Evidence, ...]:
    result: list[Evidence] = []
    for raw_id in ids:
        evidence = core.get_evidence(raw_id)
        if evidence is None:
            raise KeyError(f"unknown evidence ID: {raw_id}")
        if not core.is_evidence_active(evidence.id):
            raise ValueError(f"inactive evidence cannot support a causal assessment: {raw_id}")
        result.append(evidence)
    if len({item.id for item in result}) != len(result):
        raise ValueError("causal evidence IDs must be unique")
    return tuple(result)


def assess_causality(
    core: SemanticCore,
    cause_id: PropositionId,
    effect_id: PropositionId,
    *,
    cause_observed_at: datetime | None = None,
    effect_observed_at: datetime | None = None,
    temporal_evidence_ids: tuple[str, ...] = (),
    co_observation_evidence_ids: tuple[str, ...] = (),
    reported_claim_id: PropositionId | None = None,
    mechanism: CausalMechanism | None = None,
    alternative_cause_ids: tuple[PropositionId, ...] = (),
) -> CausalAssessment:
    """Return the strongest *candidate classification* supported by supplied records.

    The caller must explicitly identify co-observation evidence and any reported
    causal claim. A mechanism is only a candidate when every declared premise
    currently has active evidence and a SUPPORTED assessment. Even then, this
    function does not create a derivation, proposition, evidence, or promotion.
    """
    if cause_id == effect_id:
        raise ValueError("cause and effect must be different propositions")
    if core.get_proposition(cause_id) is None or core.get_proposition(effect_id) is None:
        raise KeyError("causal endpoints must be registered propositions")

    cause_time = _aware(cause_observed_at, "cause_observed_at")
    effect_time = _aware(effect_observed_at, "effect_observed_at")
    temporal_order = "UNKNOWN"
    gaps: list[str] = []
    evidence_ids: list[str] = []
    temporal_records: tuple[Evidence, ...] = ()
    temporal_evidence_valid = False
    if cause_time is not None and effect_time is not None:
        if len(temporal_evidence_ids) < 2:
            gaps.append("TEMPORAL_ORDER_REQUIRES_EVIDENCE_FOR_BOTH_ENDPOINTS")
        else:
            temporal_records = _active_evidence(core, temporal_evidence_ids)
            evidence_ids.extend(str(item.id) for item in temporal_records)
            observed_proposition_ids = {
                item.proposition_id for item in temporal_records
                if item.stance is EvidenceStance.SUPPORTS
            }
            if len(observed_proposition_ids) < 2:
                gaps.append("TEMPORAL_EVIDENCE_MUST_SUPPORT_BOTH_ENDPOINTS")
            if cause_id not in observed_proposition_ids:
                gaps.append("CAUSE_TEMPORAL_EVIDENCE_MISSING")
            if effect_id not in observed_proposition_ids:
                gaps.append("EFFECT_TEMPORAL_EVIDENCE_MISSING")
            temporal_evidence_valid = (
                cause_id in observed_proposition_ids and effect_id in observed_proposition_ids
            )
        if effect_time > cause_time:
            temporal_order = "CAUSE_PRECEDES_EFFECT"
        elif effect_time < cause_time:
            temporal_order = "EFFECT_PRECEDES_CAUSE"
            gaps.append("EFFECT_PRECEDES_PROPOSED_CAUSE")
        else:
            temporal_order = "SAME_RECORDED_TIME"
            gaps.append("TEMPORAL_RESOLUTION_DOES_NOT_ESTABLISH_ORDER")
    else:
        gaps.append("MISSING_TEMPORAL_OBSERVATION")

    alternatives = tuple(dict.fromkeys(alternative_cause_ids))
    for alternative in alternatives:
        if core.get_proposition(alternative) is None:
            raise KeyError(f"unknown alternative cause proposition: {alternative}")
    if cause_id in alternatives or effect_id in alternatives:
        raise ValueError("alternative causes must be distinct from the primary endpoints")

    premises: tuple[PropositionId, ...] = ()
    mechanism_id: str | None = None

    if mechanism is not None:
        if mechanism.cause_id != cause_id or mechanism.effect_id != effect_id:
            raise ValueError("mechanism endpoints do not match the assessed cause and effect")
        mechanism_valid = temporal_order != "EFFECT_PRECEDES_CAUSE"
        if not mechanism_valid:
            gaps.append("TEMPORAL_EVIDENCE_CONFLICTS_WITH_PROPOSED_CAUSAL_DIRECTION")
        if mechanism.context != core.get_proposition(cause_id).context or mechanism.context != core.get_proposition(effect_id).context:
            gaps.append("MECHANISM_CONTEXT_DOES_NOT_MATCH_BOTH_ENDPOINTS")
            mechanism_valid = False
        premises = mechanism.required_premise_ids
        for premise_id in premises:
            if core.get_proposition(premise_id) is None:
                raise KeyError(f"unknown mechanism premise: {premise_id}")
            if core.assessment_for(premise_id) is not PropositionAssessment.SUPPORTED:
                gaps.append(f"MECHANISM_PREMISE_NOT_SUPPORTED:{premise_id}")
                mechanism_valid = False
            active = core.active_evidence_for(premise_id)
            if not active:
                gaps.append(f"MECHANISM_PREMISE_HAS_NO_ACTIVE_EVIDENCE:{premise_id}")
                mechanism_valid = False
            evidence_ids.extend(str(item.id) for item in active)
        if mechanism_valid:
            mechanism_id = mechanism.mechanism_id
            return CausalAssessment(
                    CausalAssessmentKind.MECHANISM_BACKED_CANDIDATE,
                    cause_id, effect_id, temporal_order, tuple(dict.fromkeys(evidence_ids)),
                    premises, alternatives, mechanism_id,
                    tuple(gaps + ["ALTERNATIVE_EXPLANATIONS_REQUIRE_REVIEW"]),
                    "A reviewed mechanism and its declared premises have active support. "
                    "This is a provisional causal candidate, not an established causal fact.",
                )

    if reported_claim_id is not None:
        claim = core.get_proposition(reported_claim_id)
        if claim is None:
            raise KeyError(f"unknown reported causal claim: {reported_claim_id}")
        referents = {argument.referent for argument in claim.arguments}
        if cause_id not in referents or effect_id not in referents:
            raise ValueError("reported causal claim must reference both causal endpoints")
        active = tuple(
            item for item in core.active_evidence_for(reported_claim_id)
            if item.stance is EvidenceStance.SUPPORTS
        )
        if active:
            evidence_ids.extend(str(item.id) for item in active)
            return CausalAssessment(
                CausalAssessmentKind.REPORTED_ATTRIBUTION, cause_id, effect_id,
                temporal_order, tuple(dict.fromkeys(evidence_ids)), (), alternatives,
                None, tuple(gaps + ["REPORTED_ATTRIBUTION_IS_NOT_CAUSAL_VERIFICATION"]),
                "An active evidence record supports an explicit causal attribution. "
                "The system preserves it as a report, not as verified causation.",
            )
        gaps.append("REPORTED_CAUSAL_CLAIM_HAS_NO_ACTIVE_SUPPORTING_EVIDENCE")

    if co_observation_evidence_ids:
        active = _active_evidence(core, co_observation_evidence_ids)
        evidence_ids.extend(str(item.id) for item in active)
        if len(active) >= 2 and all(item.stance is EvidenceStance.SUPPORTS for item in active):
            return CausalAssessment(
                CausalAssessmentKind.CO_OCCURRENCE_ONLY, cause_id, effect_id,
                temporal_order, tuple(dict.fromkeys(evidence_ids)), (), alternatives,
                None, tuple(gaps + ["CO_OCCURRENCE_DOES_NOT_ESTABLISH_CAUSATION"]),
                "The supplied records are identified as co-observations. Co-occurrence "
                "does not identify a causal direction or rule out confounders.",
            )
        if len(active) < 2:
            gaps.append("CO_OCCURRENCE_REQUIRES_AT_LEAST_TWO_EVIDENCE_RECORDS")
        else:
            gaps.append("CO_OCCURRENCE_REQUIRES_SUPPORTING_EVIDENCE")

    if temporal_order == "CAUSE_PRECEDES_EFFECT" and temporal_evidence_valid:
        return CausalAssessment(
            CausalAssessmentKind.TEMPORAL_PRECEDENCE_ONLY, cause_id, effect_id,
            temporal_order, tuple(dict.fromkeys(evidence_ids)), (), alternatives,
            None, tuple(gaps + ["TEMPORAL_PRECEDENCE_IS_NOT_CAUSATION"]),
            "The cause candidate was observed earlier than the effect candidate. "
            "Sequence alone does not establish a causal relationship.",
        )

    return CausalAssessment(
        CausalAssessmentKind.INSUFFICIENT, cause_id, effect_id, temporal_order,
        tuple(dict.fromkeys(evidence_ids)), premises, alternatives, mechanism_id,
        tuple(gaps + ["NO_CAUSAL_MECHANISM_OR_VERIFIED_DESIGN"]),
        "The available records do not warrant a causal conclusion.",
    )
