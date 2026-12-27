"""Evidence-linked, multi-dimensional evaluation of candidate actions.

This is an assessment record, not a universal reward function or action
selector. Each dimension remains independent. A later goal-specific policy may
interpret these dimensions, but this module never collapses them into one score.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from uuid import uuid4


class EvaluationDimension(str, Enum):
    """Independent properties that may matter when considering an action."""

    GOAL_PROGRESS = "GOAL_PROGRESS"
    INFORMATION_GAIN = "INFORMATION_GAIN"
    UNCERTAINTY_REDUCTION = "UNCERTAINTY_REDUCTION"
    RISK = "RISK"
    COST = "COST"
    REVERSIBILITY = "REVERSIBILITY"


class AssessmentDirection(str, Enum):
    """How an action is expected or observed to change one dimension."""

    INCREASE = "INCREASE"
    DECREASE = "DECREASE"
    NO_CHANGE = "NO_CHANGE"
    MIXED = "MIXED"
    UNKNOWN = "UNKNOWN"


class AssessmentMagnitude(str, Enum):
    """Qualitative magnitude; deliberately not a numeric utility scale."""

    NONE = "NONE"
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    SEVERE = "SEVERE"
    UNKNOWN = "UNKNOWN"


class AssessmentBasis(str, Enum):
    PREDICTED = "PREDICTED"
    OBSERVED = "OBSERVED"
    UNKNOWN = "UNKNOWN"


class ConfidenceLevel(str, Enum):
    """Ordinal confidence label, not a probability."""

    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class DimensionAssessment:
    """One evidence-linked assessment of one action dimension.

    Evidence identifiers may refer to observations, hypotheses, rules, or
    other inspectable records. They are identifiers only; this class does not
    claim that a cited hypothesis is true or that a predicted effect occurred.
    """

    dimension: EvaluationDimension
    direction: AssessmentDirection
    magnitude: AssessmentMagnitude
    basis: AssessmentBasis
    confidence: ConfidenceLevel
    evidence_ids: tuple[str, ...]
    rationale: str

    def __post_init__(self) -> None:
        if not isinstance(self.dimension, EvaluationDimension):
            raise TypeError("dimension must be an EvaluationDimension")
        if not isinstance(self.direction, AssessmentDirection):
            raise TypeError("direction must be an AssessmentDirection")
        if not isinstance(self.magnitude, AssessmentMagnitude):
            raise TypeError("magnitude must be an AssessmentMagnitude")
        if not isinstance(self.basis, AssessmentBasis):
            raise TypeError("basis must be an AssessmentBasis")
        if not isinstance(self.confidence, ConfidenceLevel):
            raise TypeError("confidence must be a ConfidenceLevel")
        if not isinstance(self.rationale, str) or not self.rationale.strip():
            raise ValueError("assessment rationale must be non-empty")

        evidence = tuple(self.evidence_ids)
        if any(not isinstance(item, str) or not item.strip() for item in evidence):
            raise ValueError("evidence identifiers must be non-empty strings")
        if len(evidence) != len(set(evidence)):
            raise ValueError("evidence identifiers must be unique")
        object.__setattr__(self, "evidence_ids", evidence)

        if self.basis is AssessmentBasis.UNKNOWN:
            if (
                self.direction is not AssessmentDirection.UNKNOWN
                or self.magnitude is not AssessmentMagnitude.UNKNOWN
                or self.confidence is not ConfidenceLevel.UNKNOWN
                or evidence
            ):
                raise ValueError(
                    "unknown assessments must use UNKNOWN direction, magnitude, "
                    "and confidence, with no evidence identifiers"
                )
        else:
            if self.direction is AssessmentDirection.UNKNOWN:
                raise ValueError("assessed dimensions need a known direction")
            if self.magnitude is AssessmentMagnitude.UNKNOWN:
                raise ValueError("assessed dimensions need a known magnitude")
            if self.confidence is ConfidenceLevel.UNKNOWN:
                raise ValueError("assessed dimensions need an explicit confidence level")
            if not evidence:
                raise ValueError("assessed dimensions require at least one evidence identifier")


@dataclass(frozen=True)
class ActionEvaluation:
    """A vector of independent assessments for one candidate action."""

    action_id: str
    environment_id: str
    assessments: tuple[DimensionAssessment, ...]
    goal_id: str | None = None
    id: str = field(default_factory=lambda: str(uuid4()))

    def __post_init__(self) -> None:
        if not isinstance(self.action_id, str) or not self.action_id.strip():
            raise ValueError("action_id must be non-empty")
        if not isinstance(self.environment_id, str) or not self.environment_id.strip():
            raise ValueError("environment_id must be non-empty")
        if self.goal_id is not None and (
            not isinstance(self.goal_id, str) or not self.goal_id.strip()
        ):
            raise ValueError("goal_id must be non-empty when supplied")
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("evaluation id must be non-empty")
        items = tuple(self.assessments)
        if not items:
            raise ValueError("an action evaluation needs at least one dimension assessment")
        if any(not isinstance(item, DimensionAssessment) for item in items):
            raise TypeError("assessments must contain DimensionAssessment records")
        dimensions = [item.dimension for item in items]
        if len(dimensions) != len(set(dimensions)):
            raise ValueError("each evaluation may assess a dimension only once")
        object.__setattr__(self, "assessments", items)

    def assessment_for(
        self, dimension: EvaluationDimension
    ) -> DimensionAssessment | None:
        """Return the supplied assessment, or None when the dimension was omitted."""
        return next(
            (item for item in self.assessments if item.dimension is dimension),
            None,
        )


class OutcomeComparisonStatus(str, Enum):
    MATCH = "MATCH"
    DIFFERENT = "DIFFERENT"
    PREDICTED_ONLY = "PREDICTED_ONLY"
    OBSERVED_ONLY = "OBSERVED_ONLY"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class DimensionOutcomeComparison:
    dimension: EvaluationDimension
    status: OutcomeComparisonStatus
    predicted: DimensionAssessment | None
    observed: DimensionAssessment | None


@dataclass(frozen=True)
class ActionOutcomeComparison:
    """Compare a prediction with a later observation without asserting causation."""

    action_id: str
    environment_id: str
    predicted_evaluation_id: str
    observed_evaluation_id: str
    dimensions: tuple[DimensionOutcomeComparison, ...]
    goal_id: str | None = None

    def __post_init__(self) -> None:
        for name in (
            "action_id",
            "environment_id",
            "predicted_evaluation_id",
            "observed_evaluation_id",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if self.goal_id is not None and (
            not isinstance(self.goal_id, str) or not self.goal_id.strip()
        ):
            raise ValueError("goal_id must be non-empty when supplied")
        items = tuple(self.dimensions)
        if any(not isinstance(item, DimensionOutcomeComparison) for item in items):
            raise TypeError("dimensions must contain DimensionOutcomeComparison records")
        dimension_ids = [item.dimension for item in items]
        if len(dimension_ids) != len(set(dimension_ids)):
            raise ValueError("each dimension may be compared only once")
        object.__setattr__(self, "dimensions", items)


class ActionEvaluator:
    """Create validated, evidence-linked action evaluation vectors.

    The evaluator intentionally does not rank or select actions. Goal-specific
    preferences, constraints, and trade-offs belong in a separate decision
    policy and must be declared rather than assumed here.
    """

    def evaluate(
        self,
        action_id: str,
        environment_id: str,
        assessments: tuple[DimensionAssessment, ...],
        *,
        goal_id: str | None = None,
    ) -> ActionEvaluation:
        return ActionEvaluation(
            action_id=action_id,
            environment_id=environment_id,
            assessments=assessments,
            goal_id=goal_id,
        )

    def compare_prediction_to_observation(
        self,
        predicted: ActionEvaluation,
        observed: ActionEvaluation,
    ) -> ActionOutcomeComparison:
        """Measure prediction/observation agreement, not action causation."""
        if predicted.action_id != observed.action_id:
            raise ValueError("evaluations must refer to the same action")
        if predicted.environment_id != observed.environment_id:
            raise ValueError("evaluations must refer to the same environment")
        if predicted.goal_id != observed.goal_id:
            raise ValueError("evaluations must refer to the same goal context")
        if any(
            item.basis not in (AssessmentBasis.PREDICTED, AssessmentBasis.UNKNOWN)
            for item in predicted.assessments
        ):
            raise ValueError("predicted evaluation must contain PREDICTED or UNKNOWN assessments")
        if any(
            item.basis not in (AssessmentBasis.OBSERVED, AssessmentBasis.UNKNOWN)
            for item in observed.assessments
        ):
            raise ValueError("observed evaluation must contain OBSERVED or UNKNOWN assessments")

        predicted_by_dimension = {item.dimension: item for item in predicted.assessments}
        observed_by_dimension = {item.dimension: item for item in observed.assessments}
        comparisons = []
        for dimension in EvaluationDimension:
            expected = predicted_by_dimension.get(dimension)
            actual = observed_by_dimension.get(dimension)
            if expected is None and actual is None:
                continue
            if expected is None:
                status = OutcomeComparisonStatus.OBSERVED_ONLY
            elif actual is None:
                status = OutcomeComparisonStatus.PREDICTED_ONLY
            elif (
                expected.basis is AssessmentBasis.UNKNOWN
                or actual.basis is AssessmentBasis.UNKNOWN
                or expected.direction is AssessmentDirection.UNKNOWN
                or actual.direction is AssessmentDirection.UNKNOWN
            ):
                status = OutcomeComparisonStatus.UNKNOWN
            elif (
                expected.direction is actual.direction
                and expected.magnitude is actual.magnitude
            ):
                status = OutcomeComparisonStatus.MATCH
            else:
                status = OutcomeComparisonStatus.DIFFERENT
            comparisons.append(
                DimensionOutcomeComparison(dimension, status, expected, actual)
            )

        return ActionOutcomeComparison(
            action_id=predicted.action_id,
            environment_id=predicted.environment_id,
            predicted_evaluation_id=predicted.id,
            observed_evaluation_id=observed.id,
            dimensions=tuple(comparisons),
            goal_id=predicted.goal_id,
        )
