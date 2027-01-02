"""Conservative review of observed action-to-state transitions.

This module links existing situation snapshots and causal assessments. It
produces review candidates only: temporal order is not causation, and no
candidate is registered as a planning action or promoted into knowledge.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from eru.knowledge.core.semantic_core import (
    EvidenceStance,
    PropositionAssessment,
    SemanticCore,
)
from eru.knowledge.causal_reasoning import (
    CausalAssessment,
    CausalAssessmentKind,
    assess_causality,
)
from eru.knowledge.situation_model import (
    ChangeKind,
    SituationComparison,
    SituationSnapshot,
    compare_situations,
)


class TransitionReviewStatus(str, Enum):
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    NO_SUPPORTED_EFFECTS = "NO_SUPPORTED_EFFECTS"
    NOT_COMPARABLE = "NOT_COMPARABLE"


@dataclass(frozen=True)
class TransitionEffectReview:
    """One supported post-action change and its conservative causal assessment."""

    proposition_id: str
    change_kind: str
    event_at: datetime | None
    causal_assessment: CausalAssessment


@dataclass(frozen=True)
class ActionTransitionReview:
    """An inspectable, non-promoted candidate derived from one observed sequence."""

    action_proposition_id: str
    action_observed_at: datetime
    comparison: SituationComparison
    observed_before_proposition_ids: tuple[str, ...]
    effect_reviews: tuple[TransitionEffectReview, ...]
    unchanged_proposition_ids: tuple[str, ...]
    warnings: tuple[str, ...]
    status: TransitionReviewStatus
    canonical_state_changed: bool = False

    @property
    def causal_effect_ids(self) -> tuple[str, ...]:
        """Effects with temporal precedence evidence, not verified causation."""
        return tuple(
            item.proposition_id
            for item in self.effect_reviews
            if item.causal_assessment.kind
            is CausalAssessmentKind.TEMPORAL_PRECEDENCE_ONLY
        )


def review_action_transition(
    core: SemanticCore,
    before: SituationSnapshot,
    after: SituationSnapshot,
    *,
    action_proposition_id: str,
    action_observed_at: datetime,
) -> ActionTransitionReview:
    """Review supported changes observed after one explicitly identified action.

    The action must itself be a currently supported proposition with active
    supporting evidence. Effects must be supported in the later snapshot and
    share the action's context. Only explicit event timestamps are used for
    temporal ordering; observation time is never substituted for event time.

    The result is an association/transition review packet. It does not establish
    causation, infer deletions from omissions, mutate SemanticCore, or register
    a Planning ActionSchema.
    """
    if not isinstance(core, SemanticCore):
        raise TypeError("core must be a SemanticCore")
    if not isinstance(before, SituationSnapshot) or not isinstance(after, SituationSnapshot):
        raise TypeError("before and after must be SituationSnapshot instances")
    if not isinstance(action_proposition_id, str) or not action_proposition_id.strip():
        raise ValueError("action_proposition_id must be non-empty text")
    if not isinstance(action_observed_at, datetime):
        raise TypeError("action_observed_at must be a datetime")
    if action_observed_at.tzinfo is None or action_observed_at.utcoffset() is None:
        raise ValueError("action_observed_at must be timezone-aware")
    action_time = action_observed_at.astimezone(timezone.utc)
    if not before.captured_at <= action_time <= after.captured_at:
        raise ValueError("action time must fall within the before/after snapshot interval")

    action = core.get_proposition(action_proposition_id)
    if action is None:
        raise KeyError(f"unknown action proposition: {action_proposition_id}")
    if core.assessment_for(action.id) is not PropositionAssessment.SUPPORTED:
        raise ValueError("action proposition must currently be assessed SUPPORTED")
    action_evidence = tuple(
        item for item in core.active_evidence_for(action.id)
        if item.stance is EvidenceStance.SUPPORTS
    )
    if not action_evidence:
        raise ValueError("action proposition requires active supporting evidence")

    comparison = compare_situations(before, after)
    if before.scope != after.scope:
        return ActionTransitionReview(
            action_proposition_id, action_time, comparison, (), (), (), 
            ("SNAPSHOT_SCOPES_DIFFER", "NO_TRANSITION_MODEL_CREATED"),
            TransitionReviewStatus.NOT_COMPARABLE,
        )

    before_ids = tuple(
        str(item.proposition.id)
        for item in before.observations
        if item.assessment is PropositionAssessment.SUPPORTED
        and item.proposition.context == action.context
    )
    effect_reviews: list[TransitionEffectReview] = []
    unchanged: list[str] = []
    warnings = [
        "TEMPORAL_PRECEDENCE_IS_NOT_CAUSATION",
        "ALTERNATIVE_CAUSES_AND_CONFOUNDERS_HAVE_NOT_BEEN_EXCLUDED",
        "ONE_OBSERVED_SEQUENCE_IS_NOT_A_VALIDATED_TRANSITION_MODEL",
        "CALLER_SUPPLIED_EVENT_TIMESTAMPS_ARE_NOT_AUTHENTICATED_BY_THIS_REVIEW",
        "NO_PLANNING_ACTION_SCHEMA_WAS_REGISTERED",
    ]

    eligible_changes = {
        ChangeKind.VALUE_CHANGED,
        ChangeKind.RELATION_CHANGED,
    }
    if any(change.kind is ChangeKind.NEWLY_SUPPORTED for change in comparison.changes):
        warnings.append(
            "NEWLY_SUPPORTED_CLAIMS_ARE_NOT_ASSUMED_TO_BE_NEW_WORLD_EFFECTS"
        )
    for change in comparison.changes:
        later = change.later
        if change.kind is ChangeKind.UNCHANGED and later is not None:
            if later.proposition.context == action.context:
                unchanged.append(str(later.proposition.id))
            continue
        if change.kind not in eligible_changes or later is None:
            # In particular, disappearance from an observation set and loss of
            # support are not converted into delete effects.
            continue
        effect = later.proposition
        if effect.id == action.id:
            continue
        if effect.context != action.context:
            continue
        if later.assessment is not PropositionAssessment.SUPPORTED:
            continue
        effect_evidence = tuple(
            str(item) for item in later.active_evidence_ids
        )
        if not effect_evidence:
            continue
        evidence_ids = tuple(dict.fromkeys(
            (*[str(item.id) for item in action_evidence], *effect_evidence)
        ))
        effect_event_time = later.event_at
        if effect_event_time is not None and not (
            before.captured_at <= effect_event_time <= after.captured_at
        ):
            effect_event_time = None
            if "EFFECT_EVENT_TIME_OUTSIDE_SNAPSHOT_INTERVAL" not in warnings:
                warnings.append("EFFECT_EVENT_TIME_OUTSIDE_SNAPSHOT_INTERVAL")
        assessment = assess_causality(
            core,
            action.id,
            effect.id,
            cause_observed_at=action_time,
            effect_observed_at=effect_event_time,
            temporal_evidence_ids=evidence_ids,
        )
        effect_reviews.append(TransitionEffectReview(
            str(effect.id), change.kind.value, later.event_at, assessment,
        ))

    status = (
        TransitionReviewStatus.REVIEW_REQUIRED
        if effect_reviews else TransitionReviewStatus.NO_SUPPORTED_EFFECTS
    )
    if not effect_reviews:
        warnings.append("NO_SUPPORTED_POST_ACTION_STATE_CHANGE_WAS_IDENTIFIED")
    return ActionTransitionReview(
        action_proposition_id=action_proposition_id,
        action_observed_at=action_time,
        comparison=comparison,
        observed_before_proposition_ids=before_ids,
        effect_reviews=tuple(effect_reviews),
        unchanged_proposition_ids=tuple(unchanged),
        warnings=tuple(warnings),
        status=status,
    )
