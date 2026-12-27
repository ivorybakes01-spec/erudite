from __future__ import annotations

import unittest

from eru.knowledge.core.action_evaluation import (
    ActionEvaluation,
    AssessmentBasis,
    AssessmentDirection,
    AssessmentMagnitude,
    ConfidenceLevel,
    DimensionAssessment,
    EvaluationDimension,
)
from eru.knowledge.core.outcome_valuation import (
    OutcomeValuationEngine,
    OutcomeValuationPolicy,
    ValuationPredictionStatus,
    ValueCriterion,
    ValueJudgment,
)


class OutcomeValuationTests(unittest.TestCase):
    def _assessment(
        self, dimension, direction, magnitude=AssessmentMagnitude.MODERATE,
        *, confidence=ConfidenceLevel.HIGH,
        basis=AssessmentBasis.OBSERVED,
        evidence=("observation:1",),
    ):
        return DimensionAssessment(
            dimension, direction, magnitude, basis, confidence,
            evidence, f"Observed {dimension.value.lower()} change.",
        )

    def _criterion(self, identifier, dimension, preferred, weight=1.0):
        return ValueCriterion(
            identifier, dimension, preferred, weight,
            f"Policy preference for {dimension.value.lower()}.",
        )

    def _policy(self, criteria, *, goal_id="finish-task", environment="toy"):
        return OutcomeValuationPolicy(
            "policy-1", environment, goal_id, tuple(criteria),
            "explicit test policy",
        )

    def test_values_are_relative_to_explicit_goal_criteria(self):
        observed = ActionEvaluation(
            "open-door", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.INCREASE,
                    AssessmentMagnitude.HIGH,
                ),
                self._assessment(
                    EvaluationDimension.RISK,
                    AssessmentDirection.INCREASE,
                    AssessmentMagnitude.MODERATE,
                    confidence=ConfidenceLevel.MODERATE,
                    evidence=("observation:2",),
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "progress", EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE, 1.0,
            ),
            self._criterion(
                "safety", EvaluationDimension.RISK,
                AssessmentDirection.DECREASE, 1.0,
            ),
        ))

        result = OutcomeValuationEngine().evaluate(observed, policy)
        by_id = {item.criterion.id: item for item in result.assessments}
        self.assertEqual(by_id["progress"].judgment, ValueJudgment.FAVORABLE)
        self.assertEqual(by_id["safety"].judgment, ValueJudgment.UNFAVORABLE)
        self.assertAlmostEqual(by_id["progress"].contribution, 0.75)
        self.assertAlmostEqual(by_id["safety"].contribution, -0.3)
        self.assertAlmostEqual(result.score, 0.45)
        self.assertEqual(result.valence, ValueJudgment.MIXED)
        self.assertEqual(result.coverage, 1.0)
        self.assertTrue(result.complete)
        self.assertEqual(result.goal_id, "finish-task")

    def test_unknown_dimensions_are_not_treated_as_zero_or_negative(self):
        observed = ActionEvaluation(
            "inspect", "toy",
            (
                self._assessment(
                    EvaluationDimension.INFORMATION_GAIN,
                    AssessmentDirection.INCREASE,
                    evidence=("observation:3",),
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "information", EvaluationDimension.INFORMATION_GAIN,
                AssessmentDirection.INCREASE,
            ),
            self._criterion(
                "risk", EvaluationDimension.RISK,
                AssessmentDirection.DECREASE,
            ),
        ))

        result = OutcomeValuationEngine().evaluate(observed, policy)
        by_id = {item.criterion.id: item for item in result.assessments}
        self.assertEqual(by_id["information"].judgment, ValueJudgment.FAVORABLE)
        self.assertEqual(by_id["risk"].judgment, ValueJudgment.UNKNOWN)
        self.assertIsNone(by_id["risk"].contribution)
        self.assertAlmostEqual(result.score, 0.5)
        self.assertAlmostEqual(result.coverage, 0.5)
        self.assertFalse(result.complete)
        self.assertEqual(result.valence, ValueJudgment.FAVORABLE)

    def test_all_unknown_produces_no_score(self):
        observed = ActionEvaluation(
            "wait", "toy",
            (
                self._assessment(
                    EvaluationDimension.RISK,
                    AssessmentDirection.UNKNOWN,
                    AssessmentMagnitude.UNKNOWN,
                    confidence=ConfidenceLevel.UNKNOWN,
                    basis=AssessmentBasis.UNKNOWN,
                    evidence=(),
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "safety", EvaluationDimension.RISK,
                AssessmentDirection.DECREASE,
            ),
        ))
        result = OutcomeValuationEngine().evaluate(observed, policy)
        self.assertIsNone(result.score)
        self.assertEqual(result.coverage, 0.0)
        self.assertFalse(result.complete)
        self.assertEqual(result.valence, ValueJudgment.UNKNOWN)

    def test_no_change_is_neutral_unless_maintenance_is_preferred(self):
        observed = ActionEvaluation(
            "hold-position", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.NO_CHANGE,
                    AssessmentMagnitude.NONE,
                ),
                self._assessment(
                    EvaluationDimension.RISK,
                    AssessmentDirection.NO_CHANGE,
                    AssessmentMagnitude.NONE,
                    evidence=("observation:4",),
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "progress", EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),
            self._criterion(
                "stability", EvaluationDimension.RISK,
                AssessmentDirection.NO_CHANGE,
            ),
        ))
        result = OutcomeValuationEngine().evaluate(observed, policy)
        self.assertEqual(
            result.assessments[0].judgment, ValueJudgment.NEUTRAL
        )
        self.assertEqual(
            result.assessments[1].judgment, ValueJudgment.FAVORABLE
        )
        self.assertEqual(result.score, 0.0)
        self.assertEqual(result.valence, ValueJudgment.FAVORABLE)

    def test_zero_magnitude_does_not_create_a_false_negative(self):
        observed = ActionEvaluation(
            "tap", "toy",
            (
                self._assessment(
                    EvaluationDimension.RISK,
                    AssessmentDirection.INCREASE,
                    AssessmentMagnitude.NONE,
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "avoid-risk", EvaluationDimension.RISK,
                AssessmentDirection.NO_CHANGE,
            ),
        ))
        result = OutcomeValuationEngine().evaluate(observed, policy)
        self.assertEqual(
            result.assessments[0].judgment, ValueJudgment.NEUTRAL
        )
        self.assertEqual(result.score, 0.0)

    def test_mixed_observed_effects_remain_mixed_and_unscored(self):
        observed = ActionEvaluation(
            "trade-off", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.MIXED,
                    AssessmentMagnitude.MODERATE,
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "progress", EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),
        ))
        result = OutcomeValuationEngine().evaluate(observed, policy)
        self.assertEqual(result.valence, ValueJudgment.MIXED)
        self.assertIsNone(result.score)
        self.assertEqual(
            result.assessments[0].judgment, ValueJudgment.MIXED
        )

    def test_predicted_assessments_cannot_be_valued_as_observed_outcomes(self):
        predicted = ActionEvaluation(
            "open-door", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.INCREASE,
                    basis=AssessmentBasis.PREDICTED,
                    evidence=("hypothesis:progress",),
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "progress", EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),
        ))
        with self.assertRaisesRegex(ValueError, "requires observed assessments"):
            OutcomeValuationEngine().evaluate(predicted, policy)

    def test_policy_cannot_leak_across_environment_or_goal(self):
        observed = ActionEvaluation(
            "open-door", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.INCREASE,
                ),
            ),
            goal_id="finish-task",
        )
        engine = OutcomeValuationEngine()
        criterion = self._criterion(
            "progress", EvaluationDimension.GOAL_PROGRESS,
            AssessmentDirection.INCREASE,
        )
        with self.assertRaisesRegex(ValueError, "different environment"):
            engine.evaluate(
                observed,
                self._policy((criterion,), environment="other"),
            )
        with self.assertRaisesRegex(ValueError, "goal must exactly match"):
            engine.evaluate(
                observed,
                OutcomeValuationPolicy(
                    "other-goal", "toy", "different-goal",
                    (criterion,), "explicit policy",
                ),
            )

    def test_policy_rejects_duplicate_dimensions_and_invalid_weights(self):
        criterion = self._criterion(
            "progress", EvaluationDimension.GOAL_PROGRESS,
            AssessmentDirection.INCREASE,
        )
        with self.assertRaisesRegex(ValueError, "only once"):
            self._policy((
                criterion,
                self._criterion(
                    "progress-2", EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.DECREASE,
                ),
            ))
        with self.assertRaises(ValueError):
            self._criterion(
                "invalid", EvaluationDimension.RISK,
                AssessmentDirection.DECREASE, 0,
            )


    def test_prediction_error_is_positive_when_observed_value_is_better(self):
        predicted = ActionEvaluation(
            "open-door", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.DECREASE,
                    AssessmentMagnitude.MODERATE,
                    confidence=ConfidenceLevel.MODERATE,
                    basis=AssessmentBasis.PREDICTED,
                    evidence=("hypothesis:progress",),
                ),
            ),
            goal_id="finish-task",
        )
        observed = ActionEvaluation(
            "open-door", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.INCREASE,
                    AssessmentMagnitude.HIGH,
                    evidence=("observation:progress",),
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "progress", EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),
        ))

        error = OutcomeValuationEngine().compare_prediction_to_observation(
            predicted, observed, policy
        )
        self.assertEqual(
            error.status, ValuationPredictionStatus.POSITIVE_SURPRISE
        )
        self.assertAlmostEqual(error.total_error, 1.05)
        self.assertEqual(error.coverage, 1.0)
        self.assertTrue(error.complete)

    def test_prediction_error_is_negative_when_observed_value_is_worse(self):
        predicted = ActionEvaluation(
            "open-door", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.INCREASE,
                    AssessmentMagnitude.MODERATE,
                    confidence=ConfidenceLevel.MODERATE,
                    basis=AssessmentBasis.PREDICTED,
                    evidence=("hypothesis:progress",),
                ),
            ),
            goal_id="finish-task",
        )
        observed = ActionEvaluation(
            "open-door", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.DECREASE,
                    AssessmentMagnitude.HIGH,
                    evidence=("observation:progress",),
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "progress", EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),
        ))

        error = OutcomeValuationEngine().compare_prediction_to_observation(
            predicted, observed, policy
        )
        self.assertEqual(
            error.status, ValuationPredictionStatus.NEGATIVE_SURPRISE
        )
        self.assertAlmostEqual(error.total_error, -1.05)

    def test_prediction_error_preserves_mixed_and_unknown_criteria(self):
        predicted = ActionEvaluation(
            "open-door", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.INCREASE,
                    basis=AssessmentBasis.PREDICTED,
                    evidence=("hypothesis:progress",),
                ),
                self._assessment(
                    EvaluationDimension.RISK,
                    AssessmentDirection.UNKNOWN,
                    AssessmentMagnitude.UNKNOWN,
                    confidence=ConfidenceLevel.UNKNOWN,
                    basis=AssessmentBasis.UNKNOWN,
                    evidence=(),
                ),
            ),
            goal_id="finish-task",
        )
        observed = ActionEvaluation(
            "open-door", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.MIXED,
                    evidence=("observation:mixed",),
                ),
                self._assessment(
                    EvaluationDimension.RISK,
                    AssessmentDirection.UNKNOWN,
                    AssessmentMagnitude.UNKNOWN,
                    confidence=ConfidenceLevel.UNKNOWN,
                    basis=AssessmentBasis.UNKNOWN,
                    evidence=(),
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "progress", EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),
            self._criterion(
                "risk", EvaluationDimension.RISK,
                AssessmentDirection.DECREASE,
            ),
        ))
        error = OutcomeValuationEngine().compare_prediction_to_observation(
            predicted, observed, policy
        )
        self.assertEqual(error.status, ValuationPredictionStatus.MIXED)
        self.assertIsNone(error.total_error)
        self.assertEqual(error.coverage, 0.0)
        self.assertFalse(error.complete)
        self.assertEqual(
            error.criteria[0].status, ValuationPredictionStatus.MIXED
        )
        self.assertEqual(
            error.criteria[1].status, ValuationPredictionStatus.UNKNOWN
        )

    def test_prediction_comparison_requires_same_action_environment_and_goal(self):
        predicted = ActionEvaluation(
            "open-door", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.INCREASE,
                    basis=AssessmentBasis.PREDICTED,
                    evidence=("hypothesis:progress",),
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "progress", EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),
        ))
        engine = OutcomeValuationEngine()
        wrong_action = ActionEvaluation(
            "wait", "toy",
            (self._assessment(
                EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),),
            goal_id="finish-task",
        )
        with self.assertRaisesRegex(ValueError, "same action"):
            engine.compare_prediction_to_observation(
                predicted, wrong_action, policy
            )
        wrong_environment = ActionEvaluation(
            "open-door", "other",
            (self._assessment(
                EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),),
            goal_id="finish-task",
        )
        with self.assertRaisesRegex(ValueError, "same environment"):
            engine.compare_prediction_to_observation(
                predicted, wrong_environment, policy
            )
        wrong_goal = ActionEvaluation(
            "open-door", "toy",
            (self._assessment(
                EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),),
            goal_id="different-goal",
        )
        with self.assertRaisesRegex(ValueError, "same goal"):
            engine.compare_prediction_to_observation(
                predicted, wrong_goal, policy
            )


    def test_prediction_match_with_unknown_criteria_is_not_reported_as_complete_match(self):
        predicted = ActionEvaluation(
            "inspect", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.INCREASE,
                    basis=AssessmentBasis.PREDICTED,
                    evidence=("hypothesis:progress",),
                ),
            ),
            goal_id="finish-task",
        )
        observed = ActionEvaluation(
            "inspect", "toy",
            (
                self._assessment(
                    EvaluationDimension.GOAL_PROGRESS,
                    AssessmentDirection.INCREASE,
                    evidence=("observation:progress",),
                ),
            ),
            goal_id="finish-task",
        )
        policy = self._policy((
            self._criterion(
                "progress", EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE,
            ),
            self._criterion(
                "risk", EvaluationDimension.RISK,
                AssessmentDirection.DECREASE,
            ),
        ))
        error = OutcomeValuationEngine().compare_prediction_to_observation(
            predicted, observed, policy
        )
        self.assertEqual(error.status, ValuationPredictionStatus.UNKNOWN)
        self.assertAlmostEqual(error.total_error, 0.0)
        self.assertEqual(error.coverage, 0.5)
        self.assertFalse(error.complete)


    def test_policy_snapshot_round_trip_and_version_validation(self):
        policy = self._policy((
            self._criterion(
                "progress", EvaluationDimension.GOAL_PROGRESS,
                AssessmentDirection.INCREASE, 0.8,
            ),
            self._criterion(
                "safety", EvaluationDimension.RISK,
                AssessmentDirection.DECREASE, 1.0,
            ),
        ))
        restored = OutcomeValuationPolicy.from_dict(policy.to_dict())
        self.assertEqual(restored, policy)
        snapshot = dict(policy.to_dict())
        snapshot["version"] = 999
        with self.assertRaisesRegex(ValueError, "unsupported"):
            OutcomeValuationPolicy.from_dict(snapshot)


if __name__ == "__main__":
    unittest.main(verbosity=2)
