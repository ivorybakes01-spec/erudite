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


POLICY_FORMAT = "eru.outcome-valuation-policy"
POLICY_VERSION = 1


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
        if not isinstance(self.preferred_direction, AssessmentDirection):
            raise TypeError("preferred direction must be an AssessmentDirection")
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
            or not 0 < self.weight <= 1
        ):
            raise ValueError("criterion weight must be finite and between 0 and 1")
        if not isinstance(self.rationale, str) or not self.rationale.strip():
            raise ValueError("criterion rationale must be non-empty")

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "dimension": self.dimension.value,
            "preferred_direction": self.preferred_direction.value,
            "weight": self.weight,
            "rationale": self.rationale,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "ValueCriterion":
        if not isinstance(payload, dict):
            raise TypeError("value criterion snapshot must be an object")
        return cls(
            str(payload["id"]),
            EvaluationDimension(payload["dimension"]),
            AssessmentDirection(payload["preferred_direction"]),
            payload["weight"],
            str(payload["rationale"]),
        )


@dataclass(frozen=True)
class OutcomeValuationPolicy:
    """A context-specific value profile; no criteria are supplied by default."""

    id: str
    environment_id: str
    goal_id: str | None
    criteria: tuple[ValueCriterion, ...]
    source: str

    def __post_init__(self) -> None:
        if any(
            not isinstance(value, str) or not value.strip()
            for value in (self.id, self.environment_id, self.source)
        ):
            raise ValueError("policy ID, environment, and source must be non-empty strings")
        if self.goal_id is not None and (
            not isinstance(self.goal_id, str) or not self.goal_id.strip()
        ):
            raise ValueError("goal ID must be a non-empty string when supplied")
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

    def to_dict(self) -> dict[str, object]:
        return {
            "format": POLICY_FORMAT,
            "version": POLICY_VERSION,
            "id": self.id,
            "environment_id": self.environment_id,
            "goal_id": self.goal_id,
            "source": self.source,
            "criteria": [item.to_dict() for item in self.criteria],
        }

    @classmethod
    def from_dict(cls, payload: dict[str, object]) -> "OutcomeValuationPolicy":
        if not isinstance(payload, dict):
            raise TypeError("valuation policy snapshot must be an object")
        if payload.get("format") != POLICY_FORMAT or payload.get("version") != POLICY_VERSION:
            raise ValueError("unsupported outcome-valuation policy snapshot")
        raw_criteria = payload.get("criteria")
        if not isinstance(raw_criteria, list):
            raise TypeError("valuation policy criteria must be a list")
        return cls(
            str(payload["id"]),
            str(payload["environment_id"]),
            None if payload.get("goal_id") is None else str(payload["goal_id"]),
            tuple(ValueCriterion.from_dict(item) for item in raw_criteria),
            str(payload["source"]),
        )


@dataclass(frozen=True)
class OutcomeValueAssessment:
    criterion: ValueCriterion
    assessment: DimensionAssessment | None
    judgment: ValueJudgment
    contribution: float | None
    evidence_ids: tuple[str, ...]
    explanation: str


class ValuationPredictionStatus(str, Enum):
    MATCH = "MATCH"
    POSITIVE_SURPRISE = "POSITIVE_SURPRISE"
    NEGATIVE_SURPRISE = "NEGATIVE_SURPRISE"
    MIXED = "MIXED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class CriterionPredictionError:
    criterion_id: str
    predicted_judgment: ValueJudgment
    observed_judgment: ValueJudgment
    predicted_contribution: float | None
    observed_contribution: float | None
    error: float | None
    status: ValuationPredictionStatus


@dataclass(frozen=True)
class OutcomeValuation:
    """Inspectable, possibly partial value signal for one action evaluation."""

    policy_id: str
    evaluation_id: str
    action_id: str
    environment_id: str
    goal_id: str | None
    basis: AssessmentBasis
    assessments: tuple[OutcomeValueAssessment, ...]
    valence: ValueJudgment
    score: float | None
    coverage: float
    complete: bool
    explanation: str


@dataclass(frozen=True)
class OutcomePredictionError:
    policy_id: str
    predicted_evaluation_id: str
    observed_evaluation_id: str
    action_id: str
    environment_id: str
    goal_id: str | None
    criteria: tuple[CriterionPredictionError, ...]
    status: ValuationPredictionStatus
    total_error: float | None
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
    """Evaluate predicted or observed action effects with an explicit value policy.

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
        """Value an actual observed outcome under an explicit policy."""
        return self._evaluate(observed, policy, required_basis=AssessmentBasis.OBSERVED)

    def evaluate_prediction(
        self,
        predicted: ActionEvaluation,
        policy: OutcomeValuationPolicy,
    ) -> OutcomeValuation:
        """Value predicted effects without presenting them as actual outcomes."""
        return self._evaluate(predicted, policy, required_basis=AssessmentBasis.PREDICTED)

    def _evaluate(
        self,
        evaluation: ActionEvaluation,
        policy: OutcomeValuationPolicy,
        *,
        required_basis: AssessmentBasis,
    ) -> OutcomeValuation:
        if not isinstance(evaluation, ActionEvaluation):
            raise TypeError("evaluation must be an ActionEvaluation")
        if not isinstance(policy, OutcomeValuationPolicy):
            raise TypeError("policy must be an OutcomeValuationPolicy")
        if evaluation.environment_id != policy.environment_id:
            raise ValueError("valuation policy belongs to a different environment")
        if evaluation.goal_id != policy.goal_id:
            raise ValueError("valuation policy goal must exactly match the evaluation")
        if any(
            item.basis not in {required_basis, AssessmentBasis.UNKNOWN}
            for item in evaluation.assessments
        ):
            basis_label = "observed" if required_basis is AssessmentBasis.OBSERVED else "predicted"
            raise ValueError(f"{basis_label} valuation requires {basis_label} assessments only")

        total_weight = sum(item.weight for item in policy.criteria)
        assessed_weight = 0.0
        contributions: list[float] = []
        results: list[OutcomeValueAssessment] = []

        for criterion in policy.criteria:
            assessment = evaluation.assessment_for(criterion.dimension)
            if assessment is None or assessment.basis is AssessmentBasis.UNKNOWN:
                results.append(OutcomeValueAssessment(
                    criterion, assessment, ValueJudgment.UNKNOWN, None,
                    () if assessment is None else assessment.evidence_ids,
                    "No usable assessment is available for this criterion; its value remains unknown.",
                ))
                continue

            assessed_weight += criterion.weight
            judgment, contribution, explanation = self._judge(
                criterion, assessment, required_basis=required_basis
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
            policy.id, evaluation.id, evaluation.action_id, evaluation.environment_id,
            evaluation.goal_id, required_basis, tuple(results), valence, score, coverage, complete,
            (
                "This is a goal-relative evaluation under the supplied policy. "
                "It is not a universal good/bad judgment or a claim of felt emotion. "
                f"Policy coverage: {coverage:.3f}."
            ),
        )

    def compare_prediction_to_observation(
        self,
        predicted: ActionEvaluation,
        observed: ActionEvaluation,
        policy: OutcomeValuationPolicy,
    ) -> OutcomePredictionError:
        """Compute goal-relative prediction error without updating the policy."""
        if predicted.action_id != observed.action_id:
            raise ValueError("predicted and observed evaluations must refer to the same action")
        if predicted.environment_id != observed.environment_id:
            raise ValueError("predicted and observed evaluations must refer to the same environment")
        if predicted.goal_id != observed.goal_id:
            raise ValueError("predicted and observed evaluations must refer to the same goal")
        predicted_value = self.evaluate_prediction(predicted, policy)
        observed_value = self.evaluate(observed, policy)

        criterion_errors: list[CriterionPredictionError] = []
        total_weight = sum(item.criterion.weight for item in predicted_value.assessments)
        compared_weight = 0.0
        numeric_errors: list[float] = []
        for expected, actual in zip(
            predicted_value.assessments, observed_value.assessments
        ):
            if expected.criterion.id != actual.criterion.id:
                raise ValueError("prediction and observation valuation criteria do not align")
            if (
                expected.judgment is ValueJudgment.MIXED
                or actual.judgment is ValueJudgment.MIXED
            ):
                status = ValuationPredictionStatus.MIXED
                error = None
            elif expected.contribution is None or actual.contribution is None:
                status = ValuationPredictionStatus.UNKNOWN
                error = None
            else:
                compared_weight += expected.criterion.weight
                error = actual.contribution - expected.contribution
                numeric_errors.append(error)
                if math.isclose(error, 0.0, rel_tol=0.0, abs_tol=1e-12):
                    status = ValuationPredictionStatus.MATCH
                elif error > 0:
                    status = ValuationPredictionStatus.POSITIVE_SURPRISE
                else:
                    status = ValuationPredictionStatus.NEGATIVE_SURPRISE
            criterion_errors.append(CriterionPredictionError(
                expected.criterion.id,
                expected.judgment,
                actual.judgment,
                expected.contribution,
                actual.contribution,
                error,
                status,
            ))

        statuses = {item.status for item in criterion_errors}
        surprise_statuses = statuses & {
            ValuationPredictionStatus.POSITIVE_SURPRISE,
            ValuationPredictionStatus.NEGATIVE_SURPRISE,
        }
        if len(surprise_statuses) == 2 or ValuationPredictionStatus.MIXED in statuses:
            overall = ValuationPredictionStatus.MIXED
        elif ValuationPredictionStatus.POSITIVE_SURPRISE in statuses:
            overall = ValuationPredictionStatus.POSITIVE_SURPRISE
        elif ValuationPredictionStatus.NEGATIVE_SURPRISE in statuses:
            overall = ValuationPredictionStatus.NEGATIVE_SURPRISE
        elif ValuationPredictionStatus.UNKNOWN in statuses:
            overall = ValuationPredictionStatus.UNKNOWN
        elif ValuationPredictionStatus.MATCH in statuses:
            overall = ValuationPredictionStatus.MATCH
        else:
            overall = ValuationPredictionStatus.UNKNOWN

        coverage = compared_weight / total_weight
        complete = math.isclose(coverage, 1.0, rel_tol=0.0, abs_tol=1e-12)
        return OutcomePredictionError(
            policy.id, predicted.id, observed.id, observed.action_id,
            observed.environment_id, observed.goal_id, tuple(criterion_errors),
            overall, sum(numeric_errors) if numeric_errors else None,
            coverage, complete,
            (
                "Positive prediction error means the observed outcome valued better "
                "than predicted under this policy; negative means worse. "
                "Unknown criteria are excluded, not treated as zero. "
                "No policy, preference, or hypothesis was updated."
            ),
        )

    @staticmethod
    def _judge(
        criterion: ValueCriterion,
        assessment: DimensionAssessment,
        *,
        required_basis: AssessmentBasis,
    ) -> tuple[ValueJudgment, float | None, str]:
        if assessment.basis is not required_basis:
            raise ValueError("assessed value dimension has the wrong evidence basis")
        if assessment.direction is AssessmentDirection.UNKNOWN:
            return (
                ValueJudgment.UNKNOWN, None,
                "The assessed direction is unresolved.",
            )
        if assessment.direction is AssessmentDirection.MIXED:
            return (
                ValueJudgment.MIXED, None,
                "The assessed effects point in more than one direction.",
            )

        magnitude = _MAGNITUDE_FACTOR[assessment.magnitude]
        if assessment.direction is AssessmentDirection.NO_CHANGE:
            judgment = (
                ValueJudgment.FAVORABLE
                if criterion.preferred_direction is AssessmentDirection.NO_CHANGE
                else ValueJudgment.NEUTRAL
            )
            return judgment, 0.0, "No change was assessed for this dimension."
        if magnitude == 0.0:
            return (
                ValueJudgment.NEUTRAL, 0.0,
                "The assessed change had no material magnitude.",
            )

        if assessment.direction is criterion.preferred_direction:
            sign = 1.0
            judgment = ValueJudgment.FAVORABLE
            explanation = "The observed direction matches the policy's preferred direction."
        else:
            sign = -1.0
            judgment = ValueJudgment.UNFAVORABLE
            explanation = "The observed direction opposes the policy's preferred direction."

        confidence = _CONFIDENCE_FACTOR[assessment.confidence]
        contribution = sign * criterion.weight * magnitude * confidence
        return judgment, contribution, (
            f"{explanation} Magnitude factor={magnitude:.2f}; "
            f"confidence factor={confidence:.2f}; criterion weight={criterion.weight:.2f}."
        )
