"""Goal-relative valuation of observed action outcomes.

This module supplies a small computational feedback signal. It does not claim
that an outcome is universally good or bad, does not model biological emotion,
and does not update preferences or beliefs. Every value judgment comes from an
explicit caller-authored policy.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math

from eru.knowledge.core.action_evaluation import (
    ActionEvaluation,
    AssessmentBasis,
    AssessmentDirection,
    AssessmentMagnitude,
    ConfidenceLevel,
    DimensionAssessment,
    EvaluationDimension,
)


class ValueJudgment(str, Enum):
    FAVORABLE = "FAVORABLE"
    UNFAVORABLE = "UNFAVORABLE"
    NEUTRAL = "NEUTRAL"
    MIXED = "MIXED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class ValueCriterion:
    """One explicitly preferred direction for one evaluation dimension."""

    id: str
    dimension: EvaluationDimension
    preferred_direction: AssessmentDirection
    weight: float
    rationale: str

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("value criterion ID must be non-empty")
        if not isinstance(self.dimension, EvaluationDimension):
            raise TypeError("criterion dimension must be an EvaluationDimension")
        if self.preferred_direction not in {
            AssessmentDirection.INCREASE,
            AssessmentDirection.DECREASE,
            AssessmentDirection.NO_CHANGE,
        }:
            raise ValueError("preferred direction must be INCREASE, DECREASE, or NO_CHANGE")
        if (
            isinstance(self.weight, bool)
            or not isinstance(self.weight, (int, float))
            or not math.isfinite(self.weight)
            or self.weight <= 0
        ):
            raise ValueError("criterion weight must be finite and positive")
        if not isinstance(self.rationale, str) or not self.rationale.strip():
            raise ValueError("criterion rationale must be non-empty")


@dataclass(frozen=True)
class OutcomeValuationPolicy:
    """A context-specific value profile; no criteria are supplied by default."""

    id: str
    environment_id: str
    goal_id: str | None
    criteria: tuple[ValueCriterion, ...]
    source: str

    def __post_init__(self) -> None:
        if not self.id.strip() or not self.environment_id.strip() or not self.source.strip():
            raise ValueError("policy ID, environment, and source must be non-empty")
        if self.goal_id is not None and not self.goal_id.strip():
            raise ValueError("goal ID must be non-empty when supplied")
        criteria = tuple(self.criteria)
        if not criteria or any(not isinstance(item, ValueCriterion) for item in criteria):
            raise ValueError("a valuation policy requires ValueCriterion records")
        ids = [item.id for item in criteria]
        dimensions = [item.dimension for item in criteria]
        if len(ids) != len(set(ids)):
            raise ValueError("value criterion IDs must be unique")
        if len(dimensions) != len(set(dimensions)):
            raise ValueError("each evaluation dimension may appear only once")
        object.__setattr__(self, "criteria", criteria)


@dataclass(frozen=True)
class OutcomeValueAssessment:
    criterion: ValueCriterion
    observed: DimensionAssessment | None
    judgment: ValueJudgment
    contribution: float | None
    evidence_ids: tuple[str, ...]
    explanation: str


@dataclass(frozen=True)
class OutcomeValuation:
    """Inspectable, possibly partial value signal for one observed action."""

    policy_id: str
    evaluation_id: str
    action_id: str
    environment_id: str
    goal_id: str | None
    assessments: tuple[OutcomeValueAssessment, ...]
    valence: ValueJudgment
    score: float | None
    coverage: float
    complete: bool
    explanation: str


_MAGNITUDE_FACTOR = {
    AssessmentMagnitude.NONE: 0.0,
    AssessmentMagnitude.LOW: 0.25,
    AssessmentMagnitude.MODERATE: 0.50,
    AssessmentMagnitude.HIGH: 0.75,
    AssessmentMagnitude.SEVERE: 1.0,
}
_CONFIDENCE_FACTOR = {
    ConfidenceLevel.LOW: 0.25,
    ConfidenceLevel.MODERATE: 0.60,
    ConfidenceLevel.HIGH: 1.0,
}


class OutcomeValuationEngine:
    """Compare observed outcome changes with an explicit value policy.

    Positive/negative signals are goal-relative. Unknown dimensions are
    omitted from the score rather than treated as zero, and coverage reports
    how much of the policy was actually assessed. The score is a weighted
    signal, not a probability, moral truth, or universal reward.
    """

    def evaluate(
        self,
        observed: ActionEvaluation,
        policy: OutcomeValuationPolicy,
    ) -> OutcomeValuation:
        if not isinstance(observed, ActionEvaluation):
            raise TypeError("observed must be an ActionEvaluation")
        if not isinstance(policy, OutcomeValuationPolicy):
            raise TypeError("policy must be an OutcomeValuationPolicy")
        if observed.environment_id != policy.environment_id:
            raise ValueError("valuation policy belongs to a different environment")
        if observed.goal_id != policy.goal_id:
            raise ValueError("valuation policy goal must exactly match the observed evaluation")
        if any(
            item.basis is AssessmentBasis.PREDICTED
            for item in observed.assessments
        ):
            raise ValueError("outcome valuation requires observed, not predicted, assessments")

        total_weight = sum(item.weight for item in policy.criteria)
        assessed_weight = 0.0
        contributions: list[float] = []
        results: list[OutcomeValueAssessment] = []

        for criterion in policy.criteria:
            assessment = observed.assessment_for(criterion.dimension)
            if assessment is None or assessment.basis is AssessmentBasis.UNKNOWN:
                results.append(OutcomeValueAssessment(
                    criterion, assessment, ValueJudgment.UNKNOWN, None,
                    () if assessment is None else assessment.evidence_ids,
                    "No observed assessment is available for this criterion; its value remains unknown.",
                ))
                continue

            assessed_weight += criterion.weight
            judgment, contribution, explanation = self._judge(
                criterion, assessment
            )
            if contribution is not None:
                contributions.append(contribution)
            results.append(OutcomeValueAssessment(
                criterion, assessment, judgment, contribution,
                assessment.evidence_ids, explanation,
            ))

        known_judgments = {
            item.judgment for item in results
            if item.judgment is not ValueJudgment.UNKNOWN
        }
        if not known_judgments:
            valence = ValueJudgment.UNKNOWN
        elif (
            ValueJudgment.MIXED in known_judgments
            or (
                ValueJudgment.FAVORABLE in known_judgments
                and ValueJudgment.UNFAVORABLE in known_judgments
            )
        ):
            valence = ValueJudgment.MIXED
        elif ValueJudgment.FAVORABLE in known_judgments:
            valence = ValueJudgment.FAVORABLE
        elif ValueJudgment.UNFAVORABLE in known_judgments:
            valence = ValueJudgment.UNFAVORABLE
        else:
            valence = ValueJudgment.NEUTRAL

        score = sum(contributions) if contributions else None
        coverage = assessed_weight / total_weight
        complete = math.isclose(coverage, 1.0, rel_tol=0.0, abs_tol=1e-12)
        return OutcomeValuation(
            policy.id, observed.id, observed.action_id, observed.environment_id,
            observed.goal_id, tuple(results), valence, score, coverage, complete,
            (
                "This is a goal-relative evaluation under the supplied policy. "
                "It is not a universal good/bad judgment or a claim of felt emotion. "
                f"Policy coverage: {coverage:.3f}."
            ),
        )

    @staticmethod
    def _judge(
        criterion: ValueCriterion,
        observed: DimensionAssessment,
    ) -> tuple[ValueJudgment, float | None, str]:
        if observed.basis is not AssessmentBasis.OBSERVED:
            raise ValueError("each assessed value dimension must have OBSERVED basis")
        if observed.direction is AssessmentDirection.UNKNOWN:
            return (
                ValueJudgment.UNKNOWN, None,
                "The observed direction is unresolved.",
            )
        if observed.direction is AssessmentDirection.MIXED:
            return (
                ValueJudgment.MIXED, None,
                "The observed effects point in more than one direction.",
            )

        magnitude = _MAGNITUDE_FACTOR[observed.magnitude]
        if magnitude == 0.0 or observed.direction is AssessmentDirection.NO_CHANGE:
            if criterion.preferred_direction is AssessmentDirection.NO_CHANGE:
                judgment = (
                    ValueJudgment.FAVORABLE
                    if observed.direction is AssessmentDirection.NO_CHANGE
                    else ValueJudgment.UNFAVORABLE
                )
            else:
                judgment = (
                    ValueJudgment.NEUTRAL
                    if observed.direction is AssessmentDirection.NO_CHANGE
                    else ValueJudgment.NEUTRAL
                )
            return judgment, 0.0, (
                "No material change was recorded for this dimension."
                if observed.direction is AssessmentDirection.NO_CHANGE
                else "The recorded change had no assessed magnitude."
            )

        if observed.direction is criterion.preferred_direction:
            sign = 1.0
            judgment = ValueJudgment.FAVORABLE
            explanation = "The observed direction matches the policy's preferred direction."
        else:
            sign = -1.0
            judgment = ValueJudgment.UNFAVORABLE
            explanation = "The observed direction opposes the policy's preferred direction."

        confidence = _CONFIDENCE_FACTOR[observed.confidence]
        contribution = sign * criterion.weight * magnitude * confidence
        return judgment, contribution, (
            f"{explanation} Magnitude factor={magnitude:.2f}; "
            f"confidence factor={confidence:.2f}; criterion weight={criterion.weight:.2f}."
        )
